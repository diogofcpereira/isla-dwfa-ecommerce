#!/usr/bin/env python3
"""A Tabela I (a pré-condição), medida no mesmo ambiente de produção das variantes.

    uv run python research/precondition.py

Três passos, cada um com 100 pedidos seguidos do gestor (scripts/measure.py):
  antes     GET /api/ti/legacy/orders/  o total num annotate(Sum), sem índice (Ficha 06)
  subquery  GET /api/v1/orders/         o total numa subquery, sem índice
  indice    GET /api/v1/orders/         o total numa subquery, com o índice em -created_at
O índice sai e volta a entrar com as migrações (shop 0002 ↔ 0003). Escreve pre-<passo>.txt (a
saída do measure.py) e pre.csv em research/results/.
"""

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

from plan import BASE_URL, COMPOSE, PASSWORD, RESULTS, ROOT, USER

STEPS = [
    ("antes", "/api/ti/legacy/orders/", "0002"),
    ("subquery", "/api/v1/orders/", "0002"),
    ("indice", "/api/v1/orders/", "0003"),
]


def compose(*cmd):
    result = subprocess.run(
        [*COMPOSE, "exec", "-T", *cmd], cwd=ROOT, capture_output=True, text=True
    )
    if result.returncode != 0:
        sys.exit(f"falhou: {' '.join(cmd)}\n{result.stdout}{result.stderr}")


def migrate(target):
    compose("backend", "python", "manage.py", "migrate", "shop", target)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("-n", type=int, default=100, help="pedidos por passo")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)

    rows = []
    try:
        for name, path, migration in STEPS:
            migrate(migration)
            cmd = [
                sys.executable, str(ROOT / "scripts" / "measure.py"), BASE_URL + path,
                "-n", str(args.n), "-u", USER, "-p", PASSWORD, "--row", USER,
            ]  # fmt: skip
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                sys.exit(f"o measure.py falhou em {name}:\n{result.stdout}{result.stderr}")
            (args.results / f"pre-{name}.txt").write_text(result.stdout)
            # A última linha é a da tabela: | `GET …` | gestor | queries | ms BD | mediana | p95 |
            cells = re.split(r"\s*\|\s*", result.stdout.strip().splitlines()[-1].strip("| "))
            rows.append([name, args.n, *cells[2:6]])
            print(f"  {name:9} {cells[2]} queries · BD {cells[3]} ms · mediana {cells[4]} ms")
    finally:
        migrate("0003")  # aconteça o que acontecer, as variantes correm com o índice
    with (args.results / "pre.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["step", "requests", "queries", "db_ms", "median_ms", "p95_ms"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
