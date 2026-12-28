# shop/tests/test_exports.py
"""M3 (Filipe): a exportação das encomendas, em modo eager (sem Redis nem worker).

Cada papel exporta o que pode ver, o ficheiro abre no Excel, e a tarefa de uma pessoa não
existe para as outras.
"""

from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from kombu.exceptions import OperationalError as BrokerDown
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from shop.exports import safe
from shop.factories import CustomerFactory, OrderFactory, OrderItemFactory, PaymentFactory
from shop.tasks import export_orders

pytestmark = pytest.mark.django_db

URL = "/api/v1/reports/orders/"
RUNNING = {"current": 500, "total": 1200}


def as_(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


@pytest.fixture
def ana():
    return CustomerFactory(user=UserFactory(username="ana"))


@pytest.fixture
def gestor():
    user = UserFactory(username="gestor")
    user.groups.add(Group.objects.get(name="gestores"))
    return user


def order_of(customer, **kwargs):
    order = OrderFactory(customer=customer, **kwargs)
    OrderItemFactory(order=order, quantity=2, unit_price="10000.50")
    return order


def export(user, body=None):
    """Pede a exportação e devolve (estado, linhas do CSV sem o cabeçalho)."""
    api = as_(user)
    accepted = api.post(URL, body or {}, format="json")
    assert accepted.status_code == 202
    assert accepted["Location"] == accepted.json()["status_url"]
    status = api.get(accepted.json()["status_url"]).json()  # eager: a tarefa já acabou
    file = api.get(status["file_url"])
    assert file["Content-Type"] == "text/csv; charset=utf-8"
    assert file["Content-Disposition"].startswith('attachment; filename="encomendas-')
    text = file.content.decode("utf-8-sig")
    return status, text.splitlines()[1:]


def test_customer_exports_only_their_orders(ana):
    order = order_of(ana, status="paid")
    PaymentFactory(order=order)
    order_of(CustomerFactory())  # de outro cliente: não pode aparecer
    status, rows = export(ana.user)
    assert status["state"] == "done" and status["error"] is None
    assert len(rows) == 1
    columns = rows[0].split(";")
    assert columns[0] == str(order.pk)
    assert columns[2:] == ["ana", "Paga", "20001,00", ""]  # vírgula decimal; recibo por enviar


def test_gestor_exports_every_order_and_can_filter_by_status(ana, gestor):
    order_of(ana, status="pending")
    order_of(CustomerFactory(), status="cancelled")
    assert len(export(gestor)[1]) == 2
    _, rows = export(gestor, {"status": "cancelled"})
    assert len(rows) == 1 and "Cancelada" in rows[0]


def test_a_customer_without_orders_gets_an_empty_file():
    assert export(UserFactory())[1] == []


def test_invalid_status_is_a_400_with_the_field(ana):
    r = as_(ana.user).post(URL, {"status": "perdida"}, format="json")
    assert r.status_code == 400 and "status" in r.json()["errors"]


def test_with_the_queue_down_the_answer_is_a_503_and_not_a_500(ana):
    with patch("shop.reports.export_orders.delay", side_effect=BrokerDown("redis down")):
        r = as_(ana.user).post(URL)
    assert r.status_code == 503
    assert r.json()["detail"].startswith("As exportações não estão disponíveis")


def test_a_task_does_not_exist_for_other_people(ana, gestor):
    task_id = as_(ana.user).post(URL).json()["id"]
    for path in (f"/api/v1/tasks/{task_id}/", f"{URL}{task_id}/file/"):
        assert as_(ana.user).get(path).status_code == 200
        assert as_(UserFactory()).get(path).status_code == 404
        assert as_(gestor).get(path).status_code == 404  # nem o gestor: é o ficheiro da Ana
        assert APIClient().get(path).status_code == 401
    assert as_(ana.user).get("/api/v1/tasks/nao-existe/").status_code == 404


def test_progress_is_published_while_it_runs(ana):
    for _ in range(4):
        order_of(ana)
    with (
        patch("shop.tasks.PROGRESS_EVERY", 2),
        patch.object(export_orders, "update_state") as update_state,
    ):
        export_orders.delay(ana.user_id)
    metas = [call.kwargs["meta"] for call in update_state.call_args_list]
    assert metas == [{"current": 2, "total": 4}, {"current": 4, "total": 4}]


@pytest.mark.parametrize(
    "celery_state,info,state,progress,has_error",
    [
        ("PENDING", None, "queued", None, False),
        ("PROGRESS", RUNNING, "running", RUNNING, False),
        ("FAILURE", RuntimeError("segredo interno"), "failed", None, True),
    ],
)
def test_task_states(ana, celery_state, info, state, progress, has_error):
    api = as_(ana.user)
    url = api.post(URL).json()["status_url"]
    with patch("shop.reports.AsyncResult") as result:
        result.return_value.state, result.return_value.info = celery_state, info
        body = api.get(url).json()
    assert (body["state"], body["progress"]) == (state, progress)
    assert bool(body["error"]) == has_error
    assert "segredo" not in str(body)  # o detalhe da exceção fica no log do worker


def test_a_username_that_looks_like_a_formula_is_escaped():
    # Um username pode começar por @ + ou -; no Excel era uma fórmula.
    assert safe("@SUM(A1)") == "'@SUM(A1)"
    assert safe("ana") == "ana"
