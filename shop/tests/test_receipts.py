# shop/tests/test_receipts.py
"""M3 (Diogo): o recibo por email, em modo eager (sem Redis: config/settings/test.py).

Os testes provam as regras: sai um só recibo, só depois do commit, repete-se quando a falha é
transitória, e um Redis em baixo não estraga o pagamento.
"""

from smtplib import SMTPServerDisconnected
from unittest.mock import patch

import pytest
from celery.exceptions import Retry
from django.core import mail
from kombu.exceptions import OperationalError as BrokerDown
from rest_framework.test import APIClient

from shop.factories import OrderFactory, OrderItemFactory, PaymentFactory
from shop.models import Payment
from shop.tasks import send_order_receipt

pytestmark = pytest.mark.django_db


def as_(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


@pytest.fixture
def order():
    order = OrderFactory()
    OrderItemFactory(order=order, quantity=2, unit_price="10000.00")
    return order


def pay(order):
    api = as_(order.customer.user)
    return api.post(f"/api/v1/orders/{order.id}/pay/", {"method": "mbway"}, format="json")


def test_receipt_has_the_lines_and_the_total(order):
    PaymentFactory(order=order, amount="20000.00", method="mbway")
    assert send_order_receipt.delay(order.pk).get() == "sent"
    (email,) = mail.outbox
    assert email.to == [order.customer.user.email]
    assert email.subject == f"Recibo da encomenda #{order.pk}"
    assert f"2 × {order.items.get().car.name} — 20 000,00 €" in email.body
    assert "Total: 20 000,00 € (MB WAY)" in email.body


def test_the_same_message_twice_sends_one_email():
    payment = PaymentFactory()
    first = send_order_receipt.delay(payment.order_id)
    again = send_order_receipt.delay(payment.order_id)  # o broker entregou duas vezes
    assert (first.get(), again.get()) == ("sent", "already-sent")
    assert len(mail.outbox) == 1
    payment.refresh_from_db()
    assert payment.receipt_sent_at is not None


def test_a_mail_server_failure_is_retried_and_nothing_is_marked_as_sent():
    payment = PaymentFactory()
    with (
        patch("shop.tasks.send_mail", side_effect=SMTPServerDisconnected("timeout")),
        patch.object(send_order_receipt, "retry", side_effect=Retry()) as retry,
        pytest.raises(Retry),
    ):
        send_order_receipt.run(payment.order_id)
    assert retry.called
    payment.refresh_from_db()
    assert payment.receipt_sent_at is None  # a transação foi desfeita: a próxima tentativa envia


def test_pay_enqueues_the_receipt_only_after_the_commit(order, django_capture_on_commit_callbacks):
    # execute=False: guarda os callbacks do on_commit sem os correr.
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        r = pay(order)
    assert r.status_code == 200 and r.json()["status"] == "paid"
    assert r.json()["receipt_sent_at"] is None
    assert len(mail.outbox) == 0  # nada saiu antes do commit

    for callback in callbacks:  # "o commit aconteceu": agora a tarefa corre
        callback()
    assert len(mail.outbox) == 1
    r = as_(order.customer.user).get(f"/api/v1/orders/{order.id}/")
    assert r.json()["receipt_sent_at"] is not None


def test_a_refused_payment_sends_no_receipt(order, django_capture_on_commit_callbacks):
    pay(order)
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        assert pay(order).status_code == 409
    assert callbacks == [] and mail.outbox == []


def test_with_redis_down_the_payment_still_works(order, django_capture_on_commit_callbacks):
    with (
        patch("shop.tasks.send_order_receipt.delay", side_effect=BrokerDown("redis down")),
        django_capture_on_commit_callbacks(execute=True),
    ):
        assert pay(order).status_code == 200
    assert Payment.objects.get(order=order).receipt_sent_at is None

    # O Redis voltou: o cliente pede o recibo outra vez.
    with django_capture_on_commit_callbacks(execute=True):
        r = as_(order.customer.user).post(f"/api/v1/orders/{order.id}/receipt/")
    assert r.status_code == 202
    assert len(mail.outbox) == 1


def test_receipt_can_only_be_asked_again_while_it_is_missing(order):
    url = f"/api/v1/orders/{order.id}/receipt/"
    owner = as_(order.customer.user)
    assert owner.post(url).status_code == 409  # ainda não foi paga
    PaymentFactory(order=order)
    send_order_receipt.delay(order.pk)
    r = owner.post(url)
    assert r.status_code == 409 and r.json()["detail"] == "O recibo desta encomenda já foi enviado."
    assert as_(OrderFactory().customer.user).post(url).status_code == 404  # de outro cliente
    assert APIClient().post(url).status_code == 401
