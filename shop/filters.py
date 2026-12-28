import django_filters

from .models import Car, Order


class CarFilter(django_filters.FilterSet):
    """Filtros do catálogo: marca, combustível, intervalo de preço e de ano."""

    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")
    min_year = django_filters.NumberFilter(field_name="year", lookup_expr="gte")
    max_year = django_filters.NumberFilter(field_name="year", lookup_expr="lte")

    class Meta:
        model = Car
        fields = ["brand", "fuel", "is_active"]


class OrderFilter(django_filters.FilterSet):
    """?status=, ?customer= (como no M1) e ?has_delivery= (M3: por agendar ou já agendadas)."""

    has_delivery = django_filters.BooleanFilter(
        field_name="delivery",
        lookup_expr="isnull",
        exclude=True,  # has_delivery=true é "delivery não é nulo"
        label="Com (true) ou sem (false) entrega agendada.",
    )

    class Meta:
        model = Order
        fields = ["status", "customer"]
