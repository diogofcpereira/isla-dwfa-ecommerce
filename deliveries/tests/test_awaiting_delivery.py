# deliveries/tests/test_awaiting_delivery.py
"""M3 (Diogo): GET /orders/?has_delivery=false dá ao gestor só as encomendas por agendar."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from deliveries.models import Delivery
from shop.factories import OrderFactory

pytestmark = pytest.mark.django_db


def test_has_delivery_filter_splits_the_paid_orders():
    gestor = UserFactory()
    gestor.groups.add(Group.objects.get(name="gestores"))
    api = APIClient()
    api.force_authenticate(user=gestor)
    waiting = OrderFactory(status="paid")
    booked = OrderFactory(status="paid")
    Delivery.objects.create(
        order=booked, scheduled_for=timezone.now() + timedelta(days=1), address="Rua A, 1"
    )

    def ids(query):
        return [o["id"] for o in api.get(f"/api/v1/orders/?status=paid{query}").json()["results"]]

    assert ids("&has_delivery=false") == [waiting.id]
    assert ids("&has_delivery=true") == [booked.id]
    assert set(ids("")) == {waiting.id, booked.id}
