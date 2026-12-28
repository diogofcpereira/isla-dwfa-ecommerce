# core/tests/test_errors.py
"""Os erros da API seguem a RFC 9457 (Problem Details)."""

import pytest
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient

from core.exceptions import message_for
from shop.factories import CustomerFactory, OrderFactory

pytestmark = pytest.mark.django_db

PROBLEM = "application/problem+json"


def test_401_is_a_problem_document():
    r = APIClient().get("/api/v1/orders/")
    assert r.status_code == 401
    assert r["Content-Type"] == PROBLEM
    body = r.json()
    assert body["type"] == "about:blank"
    assert body["title"] == "Unauthorized"
    assert body["status"] == 401
    assert body["instance"] == "/api/v1/orders/"
    assert body["detail"]


def test_404_on_someone_elses_order_is_a_problem_document():
    api = APIClient()
    api.force_authenticate(user=CustomerFactory().user)
    r = api.get(f"/api/v1/orders/{OrderFactory().id}/")
    assert r.status_code == 404
    assert r.json()["title"] == "Not Found"


def test_validation_errors_go_in_errors_by_field():
    api = APIClient()
    api.force_authenticate(user=CustomerFactory().user)
    r = api.post("/api/v1/orders/", {"items": []}, format="json")
    assert r.status_code == 400
    assert r["Content-Type"] == PROBLEM
    body = r.json()
    assert body["title"] == "Bad Request"
    assert "items" in body["errors"]


def test_409_keeps_the_error_code():
    api = APIClient()
    customer = CustomerFactory()
    api.force_authenticate(user=customer.user)
    empty = OrderFactory(customer=customer)  # sem linhas: não se pode pagar
    r = api.post(f"/api/v1/orders/{empty.id}/pay/", {"method": "card"}, format="json")
    assert r.status_code == 409
    assert r.json()["code"] == "conflict"


# ---------- M3 (Rúben): as mensagens que a SPA mostra estão em português ----------


def test_messages_of_the_framework_are_in_portuguese():
    anonymous = APIClient()
    assert anonymous.get("/api/v1/orders/").json()["detail"] == "É preciso iniciar sessão."

    api = APIClient()
    api.force_authenticate(user=CustomerFactory().user)
    r = api.post("/api/v1/deliveries/", {}, format="json")  # só gestores
    assert r.status_code == 403
    assert r.json()["detail"] == "Não tens permissão para fazer isto."
    r = api.post("/api/v1/test-drives/", {}, format="json")
    assert r.json()["errors"]["car"] == ["Este campo é obrigatório."]


def test_our_own_message_is_never_replaced():
    exc = PermissionDenied("Só o dono pode ver isto.")
    assert message_for(exc, "permission_denied", str(exc.detail)) == "Só o dono pode ver isto."


def test_an_invalid_token_is_still_a_401_problem_document():
    api = APIClient(HTTP_AUTHORIZATION="Bearer isto-nao-e-um-token")
    r = api.get("/api/v1/orders/")
    assert r.status_code == 401 and r.json()["code"] == "token_not_valid"


def test_the_login_limit_answers_in_portuguese():
    api = APIClient()
    body = {"username": "ninguem", "password": "errada"}
    codes = [api.post("/api/v1/auth/token/", body, format="json") for _ in range(11)]
    assert codes[-1].status_code == 429
    assert codes[-1].json()["detail"].startswith("Demasiados pedidos")
