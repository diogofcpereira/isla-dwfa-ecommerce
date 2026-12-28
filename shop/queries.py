"""Querysets partilhados: quem vê que encomendas, e o total de cada uma.

Usam-nos a lista de encomendas (views.py) e a exportação (tasks.py): as duas têm de mostrar
as mesmas encomendas com o mesmo total. Nasceu no Trabalho de Investigação (ramo ti) e vem
para o main no M3, com a correção de desempenho de GET /orders/ (docs/ficha-06.md).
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
