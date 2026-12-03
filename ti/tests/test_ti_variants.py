"""TI (REST vs GraphQL): as três variantes devolvem os mesmos dados e as queries não crescem.

Estes testes são a garantia de que a comparação é justa (mesmos dados, mesmas permissões)
e são também a forma de contar as queries por ecrã (a métrica "queries SQL" do artigo):
    uv run pytest ti -s     # o -s mostra a tabela das queries por variante
O tempo mede-se fora dos testes, com o k6 (pasta research/).
"""

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.factories import UserFactory
from shop.factories import CustomerFactory, OrderFactory, OrderItemFactory

pytestmark = pytest.mark.django_db

SCREEN_QUERY = """
{ orders(pagination: {limit: 20}) { totalCount results {
    id status createdAt total
    customer { id username }
    items { carName quantity unitPrice }
} } }
"""


def jwt_api(user):
    """Um cliente com um access token a sério: o GraphQL é uma view Django, não do DRF, e
    não vê o force_authenticate; com o JWT no cabeçalho, as três variantes autenticam igual."""
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return api


@pytest.fixture
def gestor_api():
    user = UserFactory()
    user.groups.add(Group.objects.get(name="gestores"))
    return jwt_api(user)


def make_orders(n):
    """`n` encomendas, cada uma de um cliente diferente, com 2 linhas."""
    for _ in range(n):
        order = OrderFactory(customer=CustomerFactory())
        OrderItemFactory.create_batch(2, order=order)


def screen_a(api):
    """Variante A: a lista e depois um pedido por cliente distinto (como a SPA faria)."""
    orders = api.get("/api/v1/orders/").json()["results"]
    customer_ids = list(dict.fromkeys(o["customer"] for o in orders))
    customers = {c: api.get(f"/api/v1/customers/{c}/").json() for c in customer_ids}
    return orders, customers


def screen_b(api):
    return api.get("/api/ti/screens/orders/").json()


def screen_c(api, path="/api/ti/graphql/"):
    r = api.post(path, {"query": SCREEN_QUERY}, format="json")
    return r.json()["data"]["orders"]


def count_queries(fn, *args):
    with CaptureQueriesContext(connection) as ctx:
        fn(*args)
    return len(ctx.captured_queries)


def test_b_and_c_return_the_same_screen(gestor_api):
    make_orders(25)
    b = screen_b(gestor_api)
    c = screen_c(gestor_api)
    assert b["count"] == c["totalCount"] == 25
    for rb, rc in zip(b["results"], c["results"], strict=True):
        assert int(rc["id"]) == rb["id"]
        assert Decimal(rc["total"]) == Decimal(rb["total"])
        assert rc["customer"]["username"] == rb["customer"]["username"]
        assert [i["carName"] for i in rc["items"]] == [i["car_name"] for i in rb["items"]]


def test_a_shows_the_same_orders_as_b(gestor_api):
    make_orders(25)
    orders, customers = screen_a(gestor_api)
    b = screen_b(gestor_api)["results"]
    assert [o["id"] for o in orders] == [o["id"] for o in b]
    names = [customers[o["customer"]]["username"] for o in orders]
    assert names == [o["customer"]["username"] for o in b]


def test_c_without_optimizer_returns_the_same_data(gestor_api):
    make_orders(5)
    assert screen_c(gestor_api) == screen_c(gestor_api, "/api/ti/graphql-no-opt/")


def test_client_only_sees_own_orders_in_b_and_c():
    make_orders(3)
    own = OrderFactory()
    OrderItemFactory(order=own)
    api = jwt_api(own.customer.user)
    assert [o["id"] for o in screen_b(api)["results"]] == [own.pk]
    assert [int(o["id"]) for o in screen_c(api)["results"]] == [own.pk]


def test_anonymous_gets_nothing():
    make_orders(2)
    api = APIClient()
    assert api.get("/api/ti/screens/orders/").status_code == 401
    assert screen_c(api)["results"] == []


@pytest.mark.parametrize(
    "variant",
    [
        "B",
        "C",
    ],
)
def test_queries_do_not_grow_with_the_page(gestor_api, variant):
    fn = screen_b if variant == "B" else screen_c
    make_orders(5)
    fn(gestor_api)  # aquece
    small = count_queries(fn, gestor_api)
    make_orders(15)
    assert count_queries(fn, gestor_api) == small


def test_queries_per_screen(gestor_api):
    """A tabela das queries por ecrã, com uma página cheia (20 encomendas de 20 clientes)."""
    make_orders(25)
    for fn in (screen_a, screen_b, screen_c):
        fn(gestor_api)  # aquece
    counts = {
        "A (lista + clientes)": count_queries(screen_a, gestor_api),
        "B (REST dedicada)": count_queries(screen_b, gestor_api),
        "C (GraphQL)": count_queries(screen_c, gestor_api),
        "C sem optimizer": count_queries(screen_c, gestor_api, "/api/ti/graphql-no-opt/"),
    }
    print("\nqueries por ecrã:", counts)
    assert counts["B (REST dedicada)"] <= 5
    assert counts["C (GraphQL)"] <= 5
    assert counts["C sem optimizer"] > 40  # o N+1: várias queries por encomenda
    assert counts["A (lista + clientes)"] > counts["B (REST dedicada)"]
