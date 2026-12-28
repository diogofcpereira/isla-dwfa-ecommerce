import logging

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger(__name__)


def database_ok():
    with connection.cursor() as cur:
        cur.execute("SELECT 1")


def redis_ok():
    cache.get("health")  # uma leitura chega para saber se o Redis responde


CHECKS = {"db": database_ok, "redis": redis_ok}


def health(request):
    """GET /api/health/ — 200 se a app fala com o PostgreSQL e com o Redis; senão 503.

    A vista decide o código de estado: sem a base de dados não há catálogo, e sem o Redis não
    há login (o limite de tentativas vive na cache) nem recibos. Nos dois casos a aplicação
    não está saudável: 503 Service Unavailable, nunca um 500 com o traceback. O corpo diz qual
    dos dois falhou, e é por isto que o Compose sabe se o contentor está pronto.
    """
    result = {}
    for name, check in CHECKS.items():
        try:
            check()
            result[name] = "ok"
        except Exception:  # cada cliente tem as suas exceções; aqui todas querem dizer o mesmo
            logger.warning("health: %s não responde", name)
            result[name] = "unavailable"
    healthy = all(value == "ok" for value in result.values())
    status = {"status": "ok" if healthy else "degraded", **result}
    return JsonResponse(status, status=200 if healthy else 503)
