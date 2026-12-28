# shop/views.py
from functools import partial

from django.db import transaction
from django.db.models import Prefetch
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.metrics import record_payment

from .filters import CarFilter, OrderFilter
from .models import Brand, Car, Customer, OrderItem, Payment
from .permissions import (
    IsGestorOrReadOnly,
    IsItemOwnerOrGestor,
    IsOwnerOrGestor,
    IsPaymentOwnerOrGestor,
    IsProfileOwnerOrGestor,
    is_gestor,
)
from .queries import order_total, visible_orders
from .serializers import (
    BrandSerializer,
    CarSerializer,
    CustomerSerializer,
    OrderItemSerializer,
    OrderSerializer,
    PaymentSerializer,
    PaySerializer,
)
from .services import (
    add_item,
    cancel_order,
    change_quantity,
    create_order,
    delete_order,
    ensure_receipt_pending,
    pay_order,
    remove_item,
)
from .tasks import enqueue_receipt


class BrandViewSet(viewsets.ModelViewSet):
    queryset = Brand.objects.all()
    serializer_class = BrandSerializer
    search_fields = ["name"]
    ordering_fields = ["name"]
    # Catálogo público: qualquer visitante vê as marcas; só gestores as criam e alteram.
    permission_classes = [IsGestorOrReadOnly]


class CarViewSet(viewsets.ModelViewSet):
    queryset = Car.objects.select_related("brand")
    serializer_class = CarSerializer
    filterset_class = CarFilter
    search_fields = ["model", "version", "code", "brand__name"]
    ordering_fields = ["price", "year", "model", "created_at"]
    ordering = ["brand__name", "model", "version"]
    # Leitura pública (catálogo); criar, alterar e apagar só para gestores.
    permission_classes = [IsGestorOrReadOnly]


class CustomerViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Perfis de cliente. Não há POST nem DELETE: o perfil nasce com a primeira
    encomenda (OrderViewSet.perform_create) e não se apaga quem já encomendou."""

    queryset = Customer.objects.select_related("user")
    serializer_class = CustomerSerializer
    search_fields = ["user__username", "user__email", "phone"]
    ordering_fields = ["user__username"]
    ordering = ["user__username"]
    permission_classes = [IsAuthenticated, IsProfileOwnerOrGestor]

    def get_queryset(self):
        qs = Customer.objects.select_related("user")
        if is_gestor(self.request.user):
            return qs
        return qs.filter(user_id=self.request.user.id)  # o cliente só vê o seu perfil


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    """Pagamentos, só de leitura: um pagamento só se cria em POST /orders/{id}/pay/."""

    queryset = Payment.objects.select_related("order")
    serializer_class = PaymentSerializer
    filterset_fields = ["method", "order"]
    ordering_fields = ["paid_at", "amount"]
    ordering = ["-paid_at"]
    permission_classes = [IsAuthenticated, IsPaymentOwnerOrGestor]

    def get_queryset(self):
        qs = Payment.objects.select_related("order__customer")
        if is_gestor(self.request.user):
            return qs
        return qs.filter(order__customer__user_id=self.request.user.id)


class OrderItemViewSet(viewsets.ModelViewSet):
    # O router usa este atributo para dar nome às rotas; os dados vêm de get_queryset.
    queryset = OrderItem.objects.select_related("car__brand")
    serializer_class = OrderItemSerializer
    filterset_fields = ["order"]
    ordering = ["id"]
    permission_classes = [IsAuthenticated, IsItemOwnerOrGestor]

    def get_queryset(self):
        qs = OrderItem.objects.select_related("car__brand", "order__customer")
        if is_gestor(self.request.user):
            return qs  # gestores veem todas as linhas
        # Um cliente só vê linhas das suas encomendas; as outras dão 404.
        return qs.filter(order__customer__user_id=self.request.user.id)

    def perform_create(self, serializer):
        # O serializer já confirmou que a encomenda é do utilizador (validate_order).
        data = serializer.validated_data
        serializer.instance = add_item(data["order"], data["car"], data["quantity"])

    def perform_update(self, serializer):
        # Só a quantidade pode mudar; o stock é acertado pela diferença.
        quantity = serializer.validated_data.get("quantity", serializer.instance.quantity)
        serializer.instance = change_quantity(serializer.instance, quantity)

    def perform_destroy(self, instance):
        remove_item(instance)  # devolve as unidades ao stock


class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    filterset_class = OrderFilter  # status, customer e (M3) has_delivery
    ordering_fields = ["created_at", "total"]
    ordering = ["-created_at"]
    permission_classes = [IsAuthenticated, IsOwnerOrGestor]

    def get_queryset(self):
        # Camada 1: um cliente só "vê" as suas encomendas (visible_orders).
        # As outras dão 404 — nem se confirma que existem.
        qs = visible_orders(self.request.user).select_related("customer__user", "payment")
        items = OrderItem.objects.select_related("car__brand").order_by("id")
        # M3: o total numa subquery, calculada só para as 20 encomendas da página.
        return qs.prefetch_related(Prefetch("items", queryset=items)).annotate(total=order_total())

    def perform_create(self, serializer):
        # O dono vem sempre do utilizador autenticado, nunca do JSON enviado.
        # get_or_create: um utilizador sem perfil de cliente (ex.: um gestor) ganha um.
        customer, _ = Customer.objects.get_or_create(user=self.request.user)
        order = create_order(customer, serializer.validated_data["items"])
        # Relê com o total calculado e as linhas, para a resposta 201.
        serializer.instance = self.get_queryset().get(pk=order.pk)

    def perform_destroy(self, instance):
        delete_order(instance)  # 409 se já foi paga; devolve o stock das linhas

    @extend_schema(
        request=PaySerializer,
        responses={
            200: OrderSerializer,
            409: OpenApiResponse(description="A encomenda já não está pendente ou não tem linhas."),
        },
    )
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        # get_object() aplica o filtro do get_queryset
        # e corre o IsOwnerOrGestor.has_object_permission.
        order = self.get_object()
        body = PaySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        pay_order(order, body.validated_data["method"])
        # M3 (Rúben): a métrica de negócio, também só depois do commit.
        transaction.on_commit(partial(record_payment, Payment.objects.get(order=order)))
        # M3: o recibo segue por email, noutro processo (o worker) e só depois do commit. A
        # resposta não espera pelo servidor de email.
        transaction.on_commit(partial(enqueue_receipt, order.pk))
        order = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(order).data)

    @extend_schema(
        request=None,
        responses={
            200: OrderSerializer,
            409: OpenApiResponse(description="A encomenda já não está pendente."),
        },
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancela uma encomenda pendente: o stock volta e ela fica no histórico."""
        cancel_order(self.get_object())
        order = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(order).data)

    @extend_schema(
        request=None,
        responses={
            202: OrderSerializer,
            409: OpenApiResponse(description="Ainda não foi paga, ou o recibo já foi enviado."),
        },
    )
    @action(detail=True, methods=["post"])
    def receipt(self, request, pk=None):
        """Volta a pôr o recibo na fila (ex.: o Redis estava em baixo quando se pagou)."""
        order = self.get_object()
        ensure_receipt_pending(order)
        transaction.on_commit(partial(enqueue_receipt, order.pk))
        order = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(order).data, status=202)
