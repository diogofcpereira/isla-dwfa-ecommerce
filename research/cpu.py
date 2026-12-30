"""CPU gasto pelos contentores, lido da API do Docker (a mesma fonte do `docker stats`).

O `docker stats` mostra uma percentagem instantânea; a API dá também o contador acumulado, em
nanossegundos de CPU. A diferença entre duas leituras é o CPU gasto entre elas, sem amostragem.
Só biblioteca-padrão: fala com o socket do Docker (/var/run/docker.sock ou DOCKER_HOST).
"""

import http.client
import json
import os
import socket
import subprocess
import time

from plan import COMPOSE, ROOT

SERVICES = {"backend": 2.0, "db": 1.0}  # limites de CPU do compose.research.yaml


class DockerSocket(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=30)
        host = os.environ.get("DOCKER_HOST", "unix:///var/run/docker.sock")
        self.path = host.removeprefix("unix://")

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def container_ids():
    ids = {}
    for service in SERVICES:
        cmd = [*COMPOSE, "ps", "-q", service]
        ids[service] = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        if not ids[service]:
            raise SystemExit(f"O contentor {service} não está a correr: research/reproduce.py")
    return ids


def snapshot(ids):
    """Segundos de CPU acumulados de cada contentor, e o instante da leitura."""
    reading = {"at": time.time()}
    for service, container in ids.items():
        connection = DockerSocket()
        connection.request("GET", f"/containers/{container}/stats?stream=false&one-shot=true")
        stats = json.load(connection.getresponse())
        connection.close()
        reading[service] = stats["cpu_stats"]["cpu_usage"]["total_usage"] / 1e9
    return reading


def spent(before, after):
    """CPU gasto entre duas leituras: segundos, e percentagem do limite de cada contentor."""
    elapsed = after["at"] - before["at"]
    result = {"elapsed_s": round(elapsed, 2)}
    for service, limit in SERVICES.items():
        seconds = after[service] - before[service]
        result[f"{service}_cpu_s"] = round(seconds, 3)
        result[f"{service}_cpu_pct"] = round(100 * seconds / (elapsed * limit), 1)
    return result
