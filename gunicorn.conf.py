"""Configuração do Gunicorn, lida sozinha da pasta onde ele arranca (M3, extra do Rúben).

Os 3 processos partilham os contadores do Prometheus por ficheiros nesta pasta. Cria-se aqui,
antes de a aplicação ser importada, porque é nesse momento que o prometheus_client escolhe
entre guardar os números em memória ou em ficheiros. Os comandos do manage.py não passam por
aqui e ficam com o modo simples.
"""

import os
import shutil

METRICS_DIR = "/tmp/drivenow-metrics"

shutil.rmtree(METRICS_DIR, ignore_errors=True)  # um arranque novo começa do zero
os.makedirs(METRICS_DIR)
os.environ["PROMETHEUS_MULTIPROC_DIR"] = METRICS_DIR


def child_exit(server, worker):
    """Um processo que morre: os contadores dele continuam a contar, os medidores não."""
    from prometheus_client.multiprocess import mark_process_dead

    mark_process_dead(worker.pid)
