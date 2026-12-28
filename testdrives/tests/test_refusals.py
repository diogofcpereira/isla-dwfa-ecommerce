# testdrives/tests/test_refusals.py
"""M3 (Rúben): o que a API recusa nos test drives: horário ocupado e ações do gestor."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from shop.factories import CarFactory, CustomerFactory
from testdrives import models

pytestmark = pytest.mark.django_db

URL = "/api/v1/test-drives/"


def as_(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


def slot():
    """Amanhã a esta hora, sem minutos: um horário válido."""
    return (timezone.now() + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)


def test_a_slot_taken_after_the_check_is_a_409_with_a_message():
    # O caso concorrente, visto por HTTP: quando o validate() correu, o horário estava livre.
    car, when = CarFactory(), slot()
    models.TestDrive.objects.create(car=car, customer=CustomerFactory(), scheduled_for=when)
    body = {"car": car.id, "scheduled_for": when.isoformat()}
    skip_check = patch(
        "testdrives.serializers.TestDriveSerializer.validate", lambda self, attrs: attrs
    )
    with skip_check:
        r = as_(UserFactory()).post(URL, body, format="json")
    assert r.status_code == 409
    assert r.json()["detail"] == "Este horário acabou de ser marcado por outro cliente."


@pytest.mark.parametrize("action", ["confirm", "decline"])
def test_only_the_gestor_decides(action):
    customer = CustomerFactory()
    drive = models.TestDrive.objects.create(
        car=CarFactory(), customer=customer, scheduled_for=slot()
    )
    url = f"{URL}{drive.id}/{action}/"
    assert APIClient().post(url).status_code == 401
    assert as_(customer.user).post(url).status_code == 403  # nem sobre o seu próprio pedido
    drive.refresh_from_db()
    assert drive.status == "requested"

    gestor = UserFactory()
    gestor.groups.add(Group.objects.get(name="gestores"))
    assert as_(gestor).post(url).status_code == 200
    r = as_(gestor).post(url)  # outra vez: já está decidido
    assert r.status_code == 409 and "já não pode mudar" in r.json()["detail"]
