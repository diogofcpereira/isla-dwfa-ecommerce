"""M3 (extra do Rúben): o que o Prometheus recolhe em /metrics."""

from datetime import timedelta

import pytest
from django.utils import timezone
from prometheus_client import REGISTRY
from rest_framework.test import APIClient

from shop.factories import OrderFactory, OrderItemFactory, PaymentFactory
from shop.models import Payment

pytestmark = pytest.mark.django_db


def value(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0


def scrape():
    response = APIClient().get("/metrics")
    assert response.status_code == 200 and response["Content-Type"].startswith("text/plain")
    return response.content.decode()


def test_each_request_counts_by_view_and_status_and_not_by_url():
    labels = {"method": "GET", "view": "car-detail", "status": "404"}
    before = value("drivenow_http_requests_total", **labels)
    APIClient().get("/api/v1/cars/999991/")
    APIClient().get("/api/v1/cars/999992/")
    assert value("drivenow_http_requests_total", **labels) == before + 2
    text = scrape()
    assert 'drivenow_http_request_db_queries_count{view="car-detail"}' in text
    assert "/api/v1/" not in text  # um URL por série enchia o Prometheus


def test_a_paid_order_counts_once_with_its_total(django_capture_on_commit_callbacks):
    order = OrderFactory()
    OrderItemFactory(order=order, quantity=2, unit_price="10000.00")
    api = APIClient()
    api.force_authenticate(user=order.customer.user)
    orders = value("drivenow_orders_paid_total", method="card")
    euros = value("drivenow_orders_paid_euros_total")
    with django_capture_on_commit_callbacks(execute=True):
        api.post(f"/api/v1/orders/{order.id}/pay/", {"method": "card"}, format="json")
        api.post(f"/api/v1/orders/{order.id}/pay/", {"method": "card"}, format="json")  # 409
    assert value("drivenow_orders_paid_total", method="card") == orders + 1
    assert value("drivenow_orders_paid_euros_total") == euros + 20000


def test_receipts_pending_only_counts_the_late_ones():
    assert "drivenow_receipts_pending 0.0" in scrape()
    PaymentFactory()  # acabado de pagar: o worker ainda está dentro do prazo
    assert "drivenow_receipts_pending 0.0" in scrape()
    Payment.objects.update(paid_at=timezone.now() - timedelta(minutes=5))
    assert "drivenow_receipts_pending 1.0" in scrape()
