"""A API da exportação das encomendas (M3, Filipe).

Exportar 50 000 encomendas demora segundos, e um pedido HTTP não deve ficar pendurado à espera:
o POST responde logo 202 Accepted e o trabalho segue para o worker. A SPA pergunta pelo
progresso e, no fim, descarrega o ficheiro.

    POST /api/v1/reports/orders/            → 202 {"id", "status_url"} + Location
    GET  /api/v1/tasks/<id>/                → {"state", "progress", "file_url", "error"}
    GET  /api/v1/reports/orders/<id>/file/  → o CSV

O id de uma tarefa não chega para a ver: guarda-se quem a pediu, e para outra pessoa a tarefa
não existe (404, como nas encomendas).
"""

from celery.result import AsyncResult
from django.core.cache import cache
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .exports import TTL, file_key
from .models import Order
from .tasks import QUEUE_DOWN, export_orders


class ExportUnavailable(APIException):
    """A fila está em baixo: 503 (tenta mais tarde), e não um 500 (temos um erro)."""

    status_code = 503
    default_detail = "As exportações não estão disponíveis neste momento. Tenta daqui a pouco."
    default_code = "unavailable"


def owner_key(task_id):
    return f"export:{task_id}:owner"


class OrdersExportSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=Order.Status.choices, required=False, help_text="Só as encomendas neste estado."
    )


class TaskAcceptedSerializer(serializers.Serializer):
    id = serializers.CharField()
    status_url = serializers.CharField()


class TaskProgressSerializer(serializers.Serializer):
    current = serializers.IntegerField()
    total = serializers.IntegerField()


class TaskStatusSerializer(serializers.Serializer):
    id = serializers.CharField()
    state = serializers.ChoiceField(choices=["queued", "running", "done", "failed"])
    progress = TaskProgressSerializer(allow_null=True)
    file_url = serializers.CharField(allow_null=True)
    error = serializers.CharField(allow_null=True)


# Os estados do Celery que interessam a quem espera; o resto (RETRY…) é "em curso".
STATES = {"PENDING": "queued", "SUCCESS": "done", "FAILURE": "failed"}


def require_owner(request, task_id):
    """Desconhecida, expirada ou de outra pessoa: a mesma resposta, para não revelar que existe."""
    if cache.get(owner_key(task_id)) != request.user.id:
        raise NotFound("Exportação não encontrada ou já expirada.")


class OrdersExportView(APIView):
    """Pede a exportação. O cliente exporta as suas encomendas; o gestor, todas."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OrdersExportSerializer,
        responses={
            202: TaskAcceptedSerializer,
            503: OpenApiResponse(description="A fila das tarefas não está a responder."),
        },
        operation_id="reports_orders_create",
    )
    def post(self, request):
        body = OrdersExportSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            task = export_orders.delay(request.user.id, body.validated_data.get("status"))
            cache.set(owner_key(task.id), request.user.id, TTL)
        except QUEUE_DOWN:
            raise ExportUnavailable from None
        url = reverse("task-status", args=[task.id])
        return Response({"id": task.id, "status_url": url}, status=202, headers={"Location": url})


class TaskStatusView(APIView):
    """O estado de uma exportação, só para quem a pediu."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: TaskStatusSerializer,
            404: OpenApiResponse(description="Desconhecida, expirada ou de outra pessoa."),
        },
        operation_id="tasks_retrieve",
    )
    def get(self, request, task_id):
        require_owner(request, task_id)
        task = AsyncResult(task_id)
        state = STATES.get(task.state, "running")
        done = state == "done"
        return Response(
            {
                "id": task_id,
                "state": state,
                "progress": task.info if task.state == "PROGRESS" else None,
                "file_url": reverse("orders-export-file", args=[task_id]) if done else None,
                # O detalhe da exceção fica no log do worker; ao utilizador não diz nada.
                "error": "A exportação falhou. Tenta outra vez." if state == "failed" else None,
            }
        )


class OrdersExportFileView(APIView):
    """O CSV de uma exportação concluída, só para quem a pediu."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            (200, "text/csv"): OpenApiTypes.BINARY,
            404: OpenApiResponse(description="Por acabar, expirada ou de outra pessoa."),
        },
        operation_id="reports_orders_file_retrieve",
    )
    def get(self, request, task_id):
        require_owner(request, task_id)
        content = cache.get(file_key(task_id))
        if content is None:
            raise NotFound("Exportação não encontrada ou já expirada.")
        name = f"encomendas-{timezone.localdate():%Y-%m-%d}.csv"
        return HttpResponse(
            content,
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )
