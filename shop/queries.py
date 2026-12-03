"""Querysets partilhados pelas três variantes do Trabalho de Investigação (REST vs GraphQL).

As variantes A (REST por recursos), B (REST dedicada) e C (GraphQL) têm de ler os mesmos
dados, com as mesmas permissões e o mesmo cálculo do total. Se cada uma tivesse o seu, a
comparação media diferenças de código e não de desenho de API.
"""

from django.db.models import DecimalField, F, OuterRef, Subquery, Sum

from .models import Order, OrderItem
from .permissions import is_gestor


def order_total():
    """Total de uma encomenda numa subquery correlacionada (Aula 09, Problema 1).

    O annotate(Sum(...)) fazia um JOIN + GROUP BY sobre as 50 000 encomendas e as linhas
    delas em cada página, antes do LIMIT 20 (216 ms na BD na medição de base da Ficha 06).
    A subquery é calculada só para as 20 encomendas devolvidas.
    """
    lines = (
        OrderItem.objects.filter(order=OuterRef("pk"))
        .order_by()
        .values("order")
        .annotate(t=Sum(F("quantity") * F("unit_price")))
        .values("t")
    )
    return Subquery(lines, output_field=DecimalField(max_digits=12, decimal_places=2))


def visible_orders(user, qs=None):
    """As encomendas que `user` pode ver: o gestor vê todas, o cliente só as suas."""
    qs = Order.objects.all() if qs is None else qs
    if not is_gestor(user):
        qs = qs.filter(customer__user_id=user.id)
    return qs
