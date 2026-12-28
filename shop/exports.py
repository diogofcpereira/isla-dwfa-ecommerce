"""O ficheiro CSV das encomendas (M3, Filipe). Escreve-o o worker (tasks.export_orders) e
serve-o a API (reports.py).

O ficheiro fica 1 hora no Redis: o worker e a API são contentores diferentes e não partilham
disco.
"""

import csv
import io

from django.utils import timezone

TTL = 3600  # segundos: o mesmo tempo que o resultado da tarefa (CELERY_RESULT_EXPIRES)
HEADER = ["Encomenda", "Data", "Cliente", "Estado", "Total (€)", "Recibo enviado"]


def file_key(task_id):
    return f"export:{task_id}:csv"


def safe(text):
    """Um texto do utilizador que comece por = + - @ seria uma fórmula no Excel: leva um '."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def moment(value):
    return timezone.localtime(value).strftime("%d/%m/%Y %H:%M") if value else ""


def order_row(order):
    payment = getattr(order, "payment", None)  # uma encomenda pendente não tem pagamento
    return [
        order.pk,
        moment(order.created_at),
        safe(order.customer.user.get_username()),
        order.get_status_display(),
        f"{order.total or 0:.2f}".replace(".", ","),
        moment(payment.receipt_sent_at if payment else None),
    ]


def orders_csv(orders, on_row=lambda done: None):
    """O CSV que o Excel em português abre sem perguntas: ponto e vírgula, vírgula decimal e BOM."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for done, order in enumerate(orders, start=1):
        writer.writerow(order_row(order))
        on_row(done)
    return "\ufeff" + out.getvalue()
