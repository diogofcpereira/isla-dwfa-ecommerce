"""Rotas do TI, sob /api/ti/ (ver config/urls.py)."""

from django.urls import path

from .rest import OrderScreenView

urlpatterns = [
    # Variante B — REST dedicada ao ecrã
    path("screens/orders/", OrderScreenView.as_view(), name="ti-orders-screen"),
]
