"""Tarefas Celery do DriveNow (o código é o da Ficha 05, adaptado ao domínio).

Três regras: a mensagem leva ids, nunca objetos (é JSON, e a linha pode ter mudado entretanto);
cada tarefa é idempotente (o broker entrega pelo menos uma vez, não exatamente uma); e só se
enfileira depois do commit (senão o worker procura uma encomenda que ainda não existe).
"""

import logging
from datetime import timedelta
from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerDown
from redis.exceptions import RedisError

from .exports import TTL, file_key, orders_csv
from .models import Order, Payment
from .queries import order_total, visible_orders
from .services import Conflict, cancel_order

logger = logging.getLogger("drivenow.orders")

# O que o .delay() levanta com o Redis em baixo: o broker, a ligação, ou (RuntimeError) o Celery
# a desistir de voltar a ligar-se ao sítio dos resultados.
QUEUE_DOWN = (BrokerDown, RedisError, RuntimeError)


def euros(value):
    """32500.00 → "32 500,00 €"."""
    return f"{value:,.2f} €".replace(",", " ").replace(".", ",")


def receipt_text(payment):
    """O corpo do email: as linhas da encomenda, o total e o método de pagamento."""
    order = payment.order
    user = order.customer.user
    lines = [
        f"  {item.quantity} × {item.car.name} — {euros(item.quantity * item.unit_price)}"
        for item in order.items.select_related("car__brand").order_by("id")
    ]
    return "\n".join(
        [
            f"Olá {user.first_name or user.username},",
            "",
            f"Recebemos o pagamento da sua encomenda #{order.pk}:",
            "",
            *lines,
            "",
            f"Total: {euros(payment.amount)} ({payment.get_method_display()})",
            "",
            "DriveNow",
        ]
    )


@shared_task(
    bind=True,
    ignore_result=True,  # o que conta é o receipt_sent_at: não se guarda o resultado no Redis
    acks_late=True,  # se o worker morrer a meio, a mensagem volta para a fila
    # Só se repete o que é transitório: um Payment.DoesNotExist falhava igual mais três vezes.
    autoretry_for=(SMTPException, ConnectionError, TimeoutError),
    retry_backoff=2,  # 2 s, 4 s, 8 s…
    retry_backoff_max=60,
    retry_jitter=True,  # ± aleatório, para as tarefas não voltarem todas ao mesmo tempo
    max_retries=3,
)
def send_order_receipt(self, order_id: int) -> str:
    """Envia o recibo da encomenda `order_id`. Correr duas vezes = correr uma."""
    with transaction.atomic():
        # select_for_update: dois workers com a mesma mensagem não enviam os dois. O segundo
        # espera pelo commit do primeiro e depois já vê o receipt_sent_at preenchido.
        payment = (
            Payment.objects.select_for_update(of=("self",))
            .select_related("order__customer__user")
            .get(order_id=order_id)
        )
        if payment.receipt_sent_at is not None:
            return "already-sent"
        user = payment.order.customer.user
        send_mail(
            subject=f"Recibo da encomenda #{order_id}",
            message=receipt_text(payment),
            from_email=None,  # DEFAULT_FROM_EMAIL
            recipient_list=[user.email],
        )
        payment.receipt_sent_at = timezone.now()
        payment.save(update_fields=["receipt_sent_at"])
    # Evento de negócio, em JSON. Ids, nunca o email nem o nome do cliente.
    logger.info(
        "receipt_sent",
        extra={"order_id": order_id, "payment_id": payment.pk, "attempt": self.request.retries + 1},
    )
    return "sent"


def enqueue_receipt(order_id):
    """Põe o recibo na fila. Corre no on_commit do pagamento.

    Se o Redis estiver em baixo, o pagamento já está gravado e a resposta tem de ser 200: o
    erro fica no log e o cliente pode voltar a pedir o recibo (POST /orders/{id}/receipt/).
    """
    try:
        send_order_receipt.delay(order_id)
    except QUEUE_DOWN:
        logger.exception("receipt_not_enqueued", extra={"order_id": order_id})


PROGRESS_EVERY = 500  # linhas: publicar o progresso em cada uma custava mais do que exportar


@shared_task(bind=True)
def export_orders(self, user_id: int, status: str | None = None) -> dict:
    """Escreve em CSV as encomendas que `user_id` pode ver (M3, Filipe).

    Publica o progresso com update_state (lê-o GET /tasks/<id>/) e deixa o ficheiro na cache.
    """
    user = get_user_model().objects.get(pk=user_id)
    orders = visible_orders(user)  # a mesma regra da lista: o cliente só exporta as suas
    if status:
        orders = orders.filter(status=status)
    total = orders.count()
    orders = (
        orders.select_related("customer__user", "payment")
        .annotate(total=order_total())
        .order_by("-created_at")
    )

    def report(done):
        if done % PROGRESS_EVERY == 0:
            self.update_state(state="PROGRESS", meta={"current": done, "total": total})

    # iterator(): lê a base de dados aos poucos, em vez de carregar 50 000 encomendas de uma vez.
    content = orders_csv(orders.iterator(chunk_size=PROGRESS_EVERY), on_row=report)
    cache.set(file_key(self.request.id), content, TTL)
    logger.info("orders_exported", extra={"user_id": user_id, "rows": total, "status": status})
    return {"rows": total}


EXPIRE_BATCH = 500  # por corrida: um atraso grande resolve-se em várias, sem uma tarefa de horas


@shared_task
def expire_pending_orders() -> int:
    """Cancela as encomendas por pagar fora do prazo e devolve o stock (M3, extra do Diogo).

    Cada encomenda na sua transação: uma que falhe não desfaz as outras. O cancel_order bloqueia
    a linha e volta a ver o estado, por isso uma encomenda paga neste instante não é cancelada.
    """
    limit = timezone.now() - timedelta(hours=settings.ORDER_EXPIRES_HOURS)
    late = Order.objects.filter(status=Order.Status.PENDING, created_at__lt=limit)
    cancelled = []
    for order in late.order_by("created_at")[:EXPIRE_BATCH]:
        try:
            cancel_order(order)
        except Conflict:
            continue  # paga ou cancelada entre a leitura e o bloqueio
        cancelled.append(order.pk)
    if cancelled:
        logger.info("orders_expired", extra={"count": len(cancelled), "order_ids": cancelled})
    return len(cancelled)
