"""TI, segundo ecrã (o detalhe de uma encomenda) e a listagem "antes" da Tabela I.

A mesma garantia do ecrã da lista: A, B, C e C0 mostram os mesmos dados, com as mesmas
permissões. Só assim as diferenças medidas com o k6 são do desenho da API.
"""

from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from shop.factories import CustomerFactory, OrderFactory, OrderItemFactory

from .test_ti_variants import count_queries, gestor_api, jwt_api, make_orders  # noqa: F401

pytestmark = pytest.mark.django_db

DETAIL_QUERY = """
query ($pk: ID!) { order(pk: $pk) {
    id status createdAt total
    customer { id username }
    items { quantity unitPrice car { id model version year fuel brand { name } } }
} }
"""


@pytest.fixture
def order():
    order = OrderFactory(customer=CustomerFactory())
    OrderItemFactory.create_batch(2, order=order)
    return order


def detail_a(api, pk):
    """Variante A: a encomenda, e depois o cliente e cada viatura (como a SPA faria)."""
    order = api.get(f"/api/v1/orders/{pk}/").json()
    customer = api.get(f"/api/v1/customers/{order['customer']}/").json()
    cars = {i["car"]: api.get(f"/api/v1/cars/{i['car']}/").json() for i in order["items"]}
    return {
        "id": order["id"],
        "status": order["status"],
        "total": Decimal(order["total"]),
        "customer": customer["username"],
        "items": [
            (
                i["quantity"],
                Decimal(i["unit_price"]),
                *(cars[i["car"]][k] for k in ("brand_name", "model", "version", "year", "fuel")),
            )
            for i in order["items"]
        ],
    }


def detail_b(api, pk):
    order = api.get(f"/api/ti/screens/orders/{pk}/").json()
    return {
        "id": order["id"],
        "status": order["status"],
        "total": Decimal(order["total"]),
        "customer": order["customer"]["username"],
        "items": [
            (
                i["quantity"],
                Decimal(i["unit_price"]),
                *(i["car"][k] for k in ("brand", "model", "version", "year", "fuel")),
            )
            for i in order["items"]
        ],
    }


def detail_c(api, pk, path="/api/ti/graphql/"):
    body = {"query": DETAIL_QUERY, "variables": {"pk": pk}}
    order = api.post(path, body, format="json").json()["data"]["order"]
    return {
        "id": int(order["id"]),
        "status": order["status"],
        "total": Decimal(order["total"]),
        "customer": order["customer"]["username"],
        "items": [
            (
                i["quantity"],
                Decimal(i["unitPrice"]),
                i["car"]["brand"]["name"],
                *(i["car"][k] for k in ("model", "version", "year", "fuel")),
            )
            for i in order["items"]
        ],
    }


def test_the_four_variants_show_the_same_detail(gestor_api, order):  # noqa: F811
    a = detail_a(gestor_api, order.pk)
    assert len(a["items"]) == 2
    assert detail_b(gestor_api, order.pk) == a
    assert detail_c(gestor_api, order.pk) == a
    assert detail_c(gestor_api, order.pk, "/api/ti/graphql-no-opt/") == a


def test_client_cannot_open_the_order_of_another_client(order):
    api = jwt_api(CustomerFactory().user)
    assert api.get(f"/api/v1/orders/{order.pk}/").status_code == 404
    assert api.get(f"/api/ti/screens/orders/{order.pk}/").status_code == 404
    body = {"query": DETAIL_QUERY, "variables": {"pk": order.pk}}
    answer = api.post("/api/ti/graphql/", body, format="json").json()
    assert (answer.get("data") or {}).get("order") is None


def test_anonymous_cannot_open_the_detail_nor_the_legacy_list(order):
    api = APIClient()
    assert api.get(f"/api/ti/screens/orders/{order.pk}/").status_code == 401
    assert api.get("/api/ti/legacy/orders/").status_code == 401


def test_queries_per_detail(gestor_api, order):  # noqa: F811
    for fn in (detail_a, detail_b, detail_c):
        fn(gestor_api, order.pk)  # aquece
    counts = {
        "A": count_queries(detail_a, gestor_api, order.pk),
        "B": count_queries(detail_b, gestor_api, order.pk),
        "C": count_queries(detail_c, gestor_api, order.pk),
        "C0": count_queries(detail_c, gestor_api, order.pk, "/api/ti/graphql-no-opt/"),
    }
    print("\nqueries por detalhe:", counts)
    assert counts["B"] <= 5 and counts["C"] <= 5
    assert counts["A"] > counts["B"] and counts["C0"] > counts["C"]


def test_legacy_list_is_the_same_list(gestor_api):  # noqa: F811
    """A Tabela I compara o mesmo ecrã: muda o cálculo do total, não a resposta."""
    make_orders(25)
    assert (
        gestor_api.get("/api/ti/legacy/orders/").json()["results"]
        == gestor_api.get("/api/v1/orders/").json()["results"]
    )
