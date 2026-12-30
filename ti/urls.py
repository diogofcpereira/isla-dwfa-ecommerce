"""Rotas do TI, sob /api/ti/ (ver config/urls.py)."""

from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from .graphql import schema, schema_no_optimizer
from .rest import LegacyOrderListView, OrderDetailScreenView, OrderScreenView
from .views import JWTGraphQLView

urlpatterns = [
    # Variante B — REST dedicada: um endpoint por ecrã
    path("screens/orders/", OrderScreenView.as_view(), name="ti-orders-screen"),
    path("screens/orders/<int:pk>/", OrderDetailScreenView.as_view(), name="ti-order-screen"),
    # Variante C — GraphQL (o login é por JWT, por isso sem CSRF): os dois ecrãs no mesmo URL
    path("graphql/", csrf_exempt(JWTGraphQLView.as_view(schema=schema)), name="ti-graphql"),
    # Variante C0 — o mesmo GraphQL sem o optimizer
    path(
        "graphql-no-opt/",
        csrf_exempt(JWTGraphQLView.as_view(schema=schema_no_optimizer)),
        name="ti-graphql-no-opt",
    ),
    # Tabela I — a lista da Ficha 06, antes da correção
    path("legacy/orders/", LegacyOrderListView.as_view(), name="ti-legacy-orders"),
]
