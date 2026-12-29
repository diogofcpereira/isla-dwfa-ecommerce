"""Métricas para o Prometheus (M3, extra do Rúben): GET /metrics.

Os logs dizem o que aconteceu a um pedido; as métricas dizem como está a aplicação agora e
como estava há uma hora. Três tipos:
  - técnicas, por view: pedidos, erros, duração e queries (alimenta-as o core/middleware.py);
  - de negócio: encomendas pagas e euros recebidos;
  - de saúde do worker: recibos por enviar há mais de um minuto (deve ser sempre 0).

O /metrics só se vê dentro da rede do Compose: o Nginx não o encaminha para fora.
"""

import os
from datetime import timedelta

from django.http import HttpResponse
from django.utils import timezone
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.multiprocess import MultiProcessCollector

# `view` é o nome da rota (order-list) e nunca o URL: /orders/1/, /orders/2/… criavam uma série
# por encomenda, e o Prometheus guarda cada série em memória.
REQUESTS = Counter(
    "drivenow_http_requests", "Pedidos à API, por view e código.", ["method", "view", "status"]
)
DURATION = Histogram(
    "drivenow_http_request_duration_seconds",
    "Duração dos pedidos, por view.",
    ["view"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
QUERIES = Histogram(
    "drivenow_http_request_db_queries",
    "Queries por pedido, por view (um N+1 vê-se aqui).",
    ["view"],
    buckets=(1, 2, 3, 5, 8, 13, 21, 50),
)
ORDERS_PAID = Counter("drivenow_orders_paid", "Encomendas pagas, por método.", ["method"])
for method in ("transfer", "financing", "card", "mbway"):
    ORDERS_PAID.labels(method)  # começam a 0: sem isto, o primeiro pagamento não se via no gráfico
EUROS_PAID = Counter("drivenow_orders_paid_euros", "Euros recebidos em encomendas pagas.")

RECEIPT_GRACE = timedelta(minutes=1)


def record_request(method, view, status, seconds, queries):
    REQUESTS.labels(method, view, status).inc()
    DURATION.labels(view).observe(seconds)
    QUERIES.labels(view).observe(queries)


def record_payment(payment):
    """Chamada com transaction.on_commit: um pagamento desfeito não conta."""
    ORDERS_PAID.labels(payment.method).inc()
    EUROS_PAID.inc(float(payment.amount))


class ReceiptsPending:
    """Lido da base de dados em cada recolha: não depende de o worker estar vivo para o dizer."""

    def describe(self):
        return []

    def collect(self):
        from shop.models import Payment  # aqui: as apps ainda não existem quando isto é importado

        limit = timezone.now() - RECEIPT_GRACE
        late = Payment.objects.filter(receipt_sent_at__isnull=True, paid_at__lt=limit).count()
        yield GaugeMetricFamily(
            "drivenow_receipts_pending", "Recibos por enviar há mais de 1 minuto.", value=late
        )


BUSINESS = CollectorRegistry()
BUSINESS.register(ReceiptsPending())


def metrics(request):
    """GET /metrics, no formato de texto do Prometheus."""
    registry = REGISTRY
    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:
        # O Gunicorn tem 3 processos, cada um com os seus contadores. Sem isto, cada recolha
        # apanhava um deles ao acaso e os números andavam para trás (ver gunicorn.conf.py).
        registry = CollectorRegistry()
        MultiProcessCollector(registry)
    body = generate_latest(registry) + generate_latest(BUSINESS)
    return HttpResponse(body, content_type=CONTENT_TYPE_LATEST)
