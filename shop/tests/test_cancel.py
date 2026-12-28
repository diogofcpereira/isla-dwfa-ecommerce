# shop/tests/test_cancel.py
"""M3 (Diogo): cancelar uma encomenda pendente devolve o stock e deixa-a no histórico."""

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from shop.factories import CarFactory, CustomerFactory, OrderFactory
from shop.models import Order
from shop.services import create_order

pytestmark = pytest.mark.django_db


def as_(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


@pytest.fixture
def car():
    return CarFactory(stock=5)


@pytest.fixture
def order(car):
    return create_order(CustomerFactory(), [{"car": car, "quantity": 2}])


def test_owner_cancels_and_the_stock_comes_back(order, car):
    car.refresh_from_db()
    assert car.stock == 3
    r = as_(order.customer.user).post(f"/api/v1/orders/{order.id}/cancel/")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert len(r.json()["items"]) == 1  # as linhas ficam: é o histórico
    car.refresh_from_db()
    assert car.stock == 5


def test_cancelling_twice_is_a_409_and_does_not_return_the_stock_twice(order, car):
    api = as_(order.customer.user)
    assert api.post(f"/api/v1/orders/{order.id}/cancel/").status_code == 200
    r = api.post(f"/api/v1/orders/{order.id}/cancel/")
    assert r.status_code == 409
    assert r.json()["detail"] == "A encomenda está 'Cancelada' e não pode ser cancelada."
    car.refresh_from_db()
    assert car.stock == 5


@pytest.mark.parametrize("status", [Order.Status.PAID, Order.Status.DELIVERED])
def test_a_paid_order_cannot_be_cancelled(status):
    order = OrderFactory(status=status)
    r = as_(order.customer.user).post(f"/api/v1/orders/{order.id}/cancel/")
    assert r.status_code == 409


def test_a_cancelled_order_cannot_be_paid(order):
    api = as_(order.customer.user)
    api.post(f"/api/v1/orders/{order.id}/cancel/")
    r = api.post(f"/api/v1/orders/{order.id}/pay/", {"method": "card"}, format="json")
    assert r.status_code == 409


def test_cancel_by_role(order):
    url = f"/api/v1/orders/{order.id}/cancel/"
    assert APIClient().post(url).status_code == 401
    assert as_(CustomerFactory().user).post(url).status_code == 404  # de outro cliente
    gestor = UserFactory()
    gestor.groups.add(Group.objects.get(name="gestores"))
    assert as_(gestor).post(url).status_code == 200
