"""Variante B do TI: REST com um endpoint dedicado a cada ecrã.

GET /api/ti/screens/orders/       o ecrã da lista: 20 encomendas com cliente, linhas e total
GET /api/ti/screens/orders/{id}/  o ecrã do detalhe: uma encomenda → linhas → viatura → marca
GET /api/ti/legacy/orders/        só para a Tabela I: a lista da Ficha 06, antes da correção

Cada endpoint devolve, numa só resposta, exatamente os campos que o ecrã mostra. Os dados, as
permissões e o total vêm de shop.queries, os mesmos das variantes A e C.
"""

from django.db.models import F, Prefetch, Sum
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated

from shop.models import Car, Customer, Order, OrderItem
from shop.queries import order_total, visible_orders
from shop.serializers import OrderSerializer

# ---- o ecrã da lista ----


class ScreenCustomerSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username")

    class Meta:
        model = Customer
        fields = ["id", "username"]


class ScreenItemSerializer(serializers.ModelSerializer):
    car_name = serializers.CharField(source="car.name")

    class Meta:
        model = OrderItem
        fields = ["car_name", "quantity", "unit_price"]


class OrderScreenSerializer(serializers.ModelSerializer):
    customer = ScreenCustomerSerializer()
    items = ScreenItemSerializer(many=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        model = Order
        fields = ["id", "status", "created_at", "total", "customer", "items"]


def screen_orders(user):
    """As encomendas que `user` vê, com tudo o que os dois ecrãs mostram já carregado."""
    items = OrderItem.objects.select_related("car__brand").order_by("id")
    return (
        visible_orders(user)
        .select_related("customer__user")
        .prefetch_related(Prefetch("items", queryset=items))
        .annotate(total=order_total())
        .order_by("-created_at")
    )


# Fora do schema.yaml: os endpoints são do estudo, não do contrato da SPA (o CI compara o schema).
@extend_schema_view(get=extend_schema(exclude=True))
class OrderScreenView(generics.ListAPIView):
    """Só leitura, paginada como as outras listas (20 por página, com o count)."""

    serializer_class = OrderScreenSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return screen_orders(self.request.user)


# ---- o ecrã do detalhe ----


class DetailCarSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(source="brand.name")

    class Meta:
        model = Car
        fields = ["id", "brand", "model", "version", "year", "fuel"]


class DetailItemSerializer(serializers.ModelSerializer):
    car = DetailCarSerializer()

    class Meta:
        model = OrderItem
        fields = ["quantity", "unit_price", "car"]


class OrderDetailScreenSerializer(OrderScreenSerializer):
    items = DetailItemSerializer(many=True)


@extend_schema_view(get=extend_schema(exclude=True))
class OrderDetailScreenView(generics.RetrieveAPIView):
    """Uma encomenda; a de outro cliente dá 404, como em /api/v1/orders/{id}/."""

    serializer_class = OrderDetailScreenSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return screen_orders(self.request.user)


# ---- a Tabela I: a lista como estava na Ficha 06 ----


@extend_schema_view(get=extend_schema(exclude=True))
class LegacyOrderListView(generics.ListAPIView):
    """GET /api/v1/orders/ como estava antes da correção: o total num annotate(Sum).

    Existe só para se medir o "antes" da Tabela I no mesmo ambiente de produção das variantes:
    o serializer e a paginação são os de hoje e só o cálculo do total é o antigo.
    """

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        items = OrderItem.objects.select_related("car__brand").order_by("id")
        line = F("items__quantity") * F("items__unit_price")
        return (
            visible_orders(self.request.user)
            .select_related("customer__user")
            .prefetch_related(Prefetch("items", queryset=items))
            .annotate(total=Sum(line))
            .order_by("-created_at")
        )
