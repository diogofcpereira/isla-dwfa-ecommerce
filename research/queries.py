#!/usr/bin/env python3
"""O que o servidor faz em cada ecrã, sem carga: pedidos, queries SQL e tempo por camada.

    uv run python research/queries.py

Pede cada ecrã 50 vezes, um pedido de cada vez, e soma o cabeçalho Server-Timing das respostas
(core/middleware.py): as queries, o tempo na base de dados e o tempo total no Django. A
diferença entre os dois é o tempo em Python: ORM, serializers ou motor do GraphQL. Escreve
queries.csv (medianas) em research/results/. O número de queries é também verificado nos testes
(ti/tests/). Só biblioteca-padrão.
"""

import argparse
import csv
import gzip
import json
import re
import statistics
import urllib.request
from pathlib import Path

from plan import BASE_URL, PAGE, PASSWORD, RESULTS, SCENARIOS, USER

GRAPHQL = {"C": "/api/ti/graphql/", "C0": "/api/ti/graphql-no-opt/"}
LIST_QUERY = (
    f"{{ orders(pagination: {{offset: {(PAGE - 1) * 20}, limit: 20}}) {{ totalCount results {{ "
    "id status createdAt total customer { id username } "
    "items { carName quantity unitPrice } } } }"
)
DETAIL_QUERY = (
    "query ($pk: ID!) { order(pk: $pk) { id status createdAt total customer { id username } "
    "items { quantity unitPrice car { id model version year fuel brand { name } } } } }"
)


class Api:
    """Um cliente HTTP que soma o que cada ecrã custou."""

    def __init__(self):
        self.token = None
        self.token = self.send("/api/v1/auth/token/", {"username": USER, "password": PASSWORD})[
            "access"
        ]
        self.reset()

    def reset(self):
        self.requests = self.queries = self.json_bytes = 0
        self.db_ms = self.app_ms = 0.0

    def send(self, path, body=None):
        headers = {"Content-Type": "application/json", "Accept-Encoding": "gzip"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(BASE_URL + path, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
            timing = response.headers.get("Server-Timing", "")
            if response.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
        if self.token:
            self.requests += 1
            self.json_bytes += len(raw)
            self.app_ms += float(re.search(r"app;dur=([\d.]+)", timing).group(1))
            self.db_ms += float(re.search(r"db;dur=([\d.]+)", timing).group(1))
            self.queries += int(re.search(r'"(\d+) queries"', timing).group(1))
        return json.loads(raw)


def show(api, screen, variant, order):
    """Os mesmos pedidos que o k6 faz (research/k6/screen.js)."""
    if variant in GRAPHQL:
        body = {"query": LIST_QUERY}
        if screen == "detalhe":
            body = {"query": DETAIL_QUERY, "variables": {"pk": order}}
        api.send(GRAPHQL[variant], body)
    elif screen == "lista":
        if variant == "B":
            api.send(f"/api/ti/screens/orders/?page={PAGE}")
            return
        page = api.send(f"/api/v1/orders/?page={PAGE}")
        for customer in dict.fromkeys(o["customer"] for o in page["results"]):
            api.send(f"/api/v1/customers/{customer}/")
    elif variant == "B":
        api.send(f"/api/ti/screens/orders/{order}/")
    else:
        detail = api.send(f"/api/v1/orders/{order}/")
        api.send(f"/api/v1/customers/{detail['customer']}/")
        for car in dict.fromkeys(i["car"] for i in detail["items"]):
            api.send(f"/api/v1/cars/{car}/")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("-n", type=int, default=50, help="vezes que cada ecrã é pedido")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)

    api = Api()
    page = api.send(f"/api/v1/orders/?page={PAGE}")
    orders = [o["id"] for o in page["results"]]
    fields = ("requests", "queries", "db_ms", "app_ms", "json_bytes")
    rows = []
    for screen in ("lista", "detalhe"):
        variants = next(s.variants for s in SCENARIOS.values() if s.screen == screen)
        samples = {v: [] for v in variants}
        for i in range(args.n + 3):  # as 3 primeiras são aquecimento
            # Intercaladas e a rodar uma posição de cada vez, como na corrida (run.py).
            for variant in variants[i % len(variants) :] + variants[: i % len(variants)]:
                api.reset()
                show(api, screen, variant, orders[i % len(orders)])
                if i >= 3:
                    samples[variant].append([getattr(api, f) for f in fields])
        for variant, values in samples.items():
            mean = [statistics.fmean(column) for column in zip(*values, strict=True)]
            median = [statistics.median(column) for column in zip(*values, strict=True)]
            row = {
                "screen": screen,
                "variant": variant,
                "requests": round(mean[0], 1),
                "queries": round(mean[1], 1),
                "db_ms": round(median[2], 1),
                "python_ms": round(median[3] - median[2], 1),
                "json_bytes": round(mean[4]),
                "orders_in_db": page["count"],
            }
            rows.append(row)
            print("  " + " · ".join(f"{k} {v}" for k, v in list(row.items())[:-1]))
    with (args.results / "queries.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
