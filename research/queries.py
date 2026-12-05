#!/usr/bin/env python3
"""Queries SQL por ecrã, de cada variante, para um CSV (a métrica "queries" do artigo).

    uv run python research/queries.py

Corre o teste test_queries_per_screen (ti/tests/test_ti_variants.py), que monta uma página
cheia (20 encomendas de 20 clientes) e conta as queries de cada variante, e escreve
research/results/queries.csv. Precisa do PostgreSQL de desenvolvimento (docker compose up -d).
O número não depende da máquina: é o mesmo em qualquer portátil com o mesmo código.
"""

import ast
import csv
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "results" / "queries.csv"
KEYS = {
    "A (lista + clientes)": "A",
    "B (REST dedicada)": "B",
    "C (GraphQL)": "C",
    "C sem optimizer": "C0",
}


def main():
    cmd = [sys.executable, "-m", "pytest", "ti", "-s", "-k", "queries_per_screen", "-p", "no:cov"]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    match = re.search(r"queries por ecrã: (\{.*\})", result.stdout)
    if result.returncode != 0 or match is None:
        sys.exit(f"o teste falhou:\n{result.stdout}\n{result.stderr}")
    counts = ast.literal_eval(match.group(1))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["variant", "queries_per_screen"])
        for label, variant in KEYS.items():
            writer.writerow([variant, counts[label]])
    print(OUT.read_text(), end="")


if __name__ == "__main__":
    main()
