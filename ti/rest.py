"""Variante B do TI: REST com um endpoint dedicado ao ecrã da lista de encomendas.

GET /api/ti/screens/orders/ devolve, numa só resposta, exatamente os campos que o ecrã
mostra: a encomenda, o nome do cliente, as linhas (viatura, quantidade, preço) e o total.
Os dados, as permissões e o total vêm de shop.queries, os mesmos das variantes A e C.
"""

from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated

from shop.models import Customer, Order, OrderItem
from shop.queries import order_total, visible_orders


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


# Fora do schema.yaml: o endpoint é do estudo, não do contrato da SPA (o CI compara o schema).
@extend_schema_view(get=extend_schema(exclude=True))
class OrderScreenView(generics.ListAPIView):
    """Só leitura, paginada como as outras listas (20 por página, com o count)."""

    serializer_class = OrderScreenSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        items = OrderItem.objects.select_related("car__brand").order_by("id")
        return (
            visible_orders(self.request.user)
            .select_related("customer__user")
            .prefetch_related(Prefetch("items", queryset=items))
            .annotate(total=order_total())
            .order_by("-created_at")
        )
