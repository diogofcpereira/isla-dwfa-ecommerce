# shop/tests/test_orders_performance.py
"""M3 (Diogo): GET /orders/ faz as mesmas queries com 5 ou 20 encomendas, e o total está certo.

O tempo mede-se fora dos testes, com 50 000 encomendas (docs/ficha-06.md). Aqui guarda-se o
que não depende do relógio: o número de queries e a forma do SQL. Se alguém voltar a somar as
linhas com um JOIN + GROUP BY, o segundo teste falha.
"""

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from shop.factories import OrderFactory, OrderItemFactory

pytestmark = pytest.mark.django_db

URL = reverse("order-list")


@pytest.fixture
def gestor_api():
    gestor = UserFactory()
    gestor.groups.add(Group.objects.get(name="gestores"))
    api = APIClient()
    api.force_authenticate(user=gestor)
    return api


def make_orders(n):
    """`n` encomendas de clientes diferentes, cada uma com duas linhas: 2 × 10 + 1 × 5 = 25."""
    for _ in range(n):
        order = OrderFactory()
        OrderItemFactory(order=order, quantity=2, unit_price=Decimal("10.00"))
        OrderItemFactory(order=order, quantity=1, unit_price=Decimal("5.00"))


def test_order_list_query_count_does_not_grow(gestor_api, django_assert_num_queries):
    make_orders(5)
    # 1 é gestor? (auth_group) · 1 COUNT da paginação · 1 encomendas · 1 linhas (prefetch)
    with django_assert_num_queries(4):
        assert gestor_api.get(URL).status_code == 200
    make_orders(15)
    with django_assert_num_queries(4):
        body = gestor_api.get(URL).json()
    assert body["count"] == 20 and len(body["results"]) == 20
    # Duas linhas por encomenda não duplicam o total nem a encomenda.
    assert {o["total"] for o in body["results"]} == {"25.00"}
    # A ordem que o índice ix_order_created_desc serve: a mais recente primeiro.
    dates = [o["created_at"] for o in body["results"]]
    assert dates == sorted(dates, reverse=True)


def test_total_is_a_subquery_and_not_a_group_by_over_every_order(gestor_api):
    make_orders(1)
    with CaptureQueriesContext(connection) as queries:
        gestor_api.get(URL)
    page = next(q["sql"] for q in queries if "SUM(" in q["sql"])
    # Fora da subquery não há JOIN com as linhas: o PostgreSQL só soma as da página.
    assert 'JOIN "shop_orderitem"' not in page
    assert "LIMIT" in page
