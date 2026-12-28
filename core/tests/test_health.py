"""O health check: 200 só se a app falar com a base de dados e com o Redis."""

from unittest.mock import patch

import pytest
from django.db import OperationalError
from redis.exceptions import ConnectionError as RedisConnectionError


@pytest.mark.django_db
def test_health_ok_when_db_and_redis_answer(client):
    r = client.get("/api/health/")
    assert r.status_code == 200
    assert r["Content-Type"] == "application/json"
    assert r.json() == {"status": "ok", "db": "ok", "redis": "ok"}


def test_health_503_when_db_is_down(client):
    # Simula a base de dados em baixo sem a parar.
    with patch("core.views.connection.cursor", side_effect=OperationalError("db down")):
        r = client.get("/api/health/")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "db": "unavailable", "redis": "ok"}


@pytest.mark.django_db
def test_health_503_when_redis_is_down(client):
    # M3: sem Redis não há login nem recibos, por isso o contentor não está pronto.
    with patch("core.views.cache.get", side_effect=RedisConnectionError("redis down")):
        r = client.get("/api/health/")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "db": "ok", "redis": "unavailable"}
