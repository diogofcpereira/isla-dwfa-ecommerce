# shop/tests/test_expiry.py
"""M3 (extra do Diogo): uma encomenda por pagar não prende o stock para sempre."""

from datetime import datetime, timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from shop.factories import CarFactory, CustomerFactory, OrderFactory
from shop.models import Order
from shop.services import create_order, pay_order
from shop.tasks import expire_pending_orders

pytestmark = pytest.mark.django_db


def order_made(hours_ago, car):
    order = create_order(CustomerFactory(), [{"car": car, "quantity": 1}])
    Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=hours_ago))
    return order


def test_only_pending_orders_past_the_deadline_are_cancelled():
    car = CarFactory(stock=10)
    late = order_made(settings.ORDER_EXPIRES_HOURS + 1, car)
    recent = order_made(settings.ORDER_EXPIRES_HOURS - 1, car)
    paid = order_made(settings.ORDER_EXPIRES_HOURS + 1, car)
    pay_order(paid, "card")
    car.refresh_from_db()
    assert car.stock == 7

    assert expire_pending_orders.delay().get() == 1

    states = {o.pk: o.status for o in Order.objects.all()}
    assert states == {late.pk: "cancelled", recent.pk: "pending", paid.pk: "paid"}
    car.refresh_from_db()
    assert car.stock == 8  # só voltou a unidade da que expirou
    assert expire_pending_orders.delay().get() == 0  # correr outra vez não faz nada


def test_the_api_says_until_when_a_pending_order_can_be_paid():
    order = OrderFactory()
    api = APIClient()
    api.force_authenticate(user=order.customer.user)
    body = api.get(f"/api/v1/orders/{order.id}/").json()
    deadline = order.created_at + timedelta(hours=settings.ORDER_EXPIRES_HOURS)
    assert datetime.fromisoformat(body["expires_at"]) == deadline
    Order.objects.update(status="paid")
    assert api.get(f"/api/v1/orders/{order.id}/").json()["expires_at"] is None


def test_the_schedule_points_to_a_task_that_exists():
    # Um nome trocado no CELERY_BEAT_SCHEDULE só se notava dias depois, nos logs do worker.
    from config import celery_app

    for entry in settings.CELERY_BEAT_SCHEDULE.values():
        assert entry["task"] in celery_app.tasks
