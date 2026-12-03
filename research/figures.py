#!/usr/bin/env python3
"""As figuras do artigo, feitas a partir dos CSV do repositório (não dos números do PDF).

    uv run --group research python research/figures.py

Lê research/results/summary.csv e runs.csv (escritos pelo analysis.py) e escreve, com a
largura de uma coluna do template IEEE (3,5 polegadas, 300 dpi):
  fig_bytes.png — kB recebidos por ecrã, por variante (média das execuções)
  fig_p95.png   — p95 do ecrã por variante: cada execução (cinzento) e a média ± desvio-padrão
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parent / "results"
LABELS = {"A": "A · REST", "B": "B · dedicada", "C": "C · GraphQL", "C0": "C0 · sem opt."}


def read(name):
    with (OUT / name).open() as f:
        return list(csv.DictReader(f))


def main():
    summary = read("summary.csv")
    runs = read("runs.csv")
    labels = [LABELS.get(s["variant"], s["variant"]) for s in summary]

    kb = [int(s["bytes_per_screen"]) / 1024 for s in summary]
    fig, ax = plt.subplots(figsize=(3.5, 2.2))
    ax.barh(labels, kb, color="0.55")
    ax.invert_yaxis()
    ax.set_xlabel("kB recebidos por ecrã (média)")
    ax.set_xlim(0, max(kb) * 1.25)
    for i, value in enumerate(kb):
        ax.text(value, i, f" {value:.1f}", va="center")
    fig.tight_layout()
    fig.savefig(OUT / "fig_bytes.png", dpi=300)

    fig, ax = plt.subplots(figsize=(3.5, 2.2))
    top = 0.0
    for i, s in enumerate(summary):
        p95 = [float(r["p95_ms"]) for r in runs if r["variant"] == s["variant"]]
        top = max(top, *p95)
        ax.scatter(p95, [i] * len(p95), color="0.7", s=8, zorder=1)
        mean, sd = float(s["p95_ms_mean"]), float(s["p95_ms_sd"])
        ax.errorbar(mean, i, xerr=sd, fmt="o", color="black", zorder=2)
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_xlabel("p95 do ecrã (ms)")
    ax.set_xlim(0, top * 1.15)
    fig.tight_layout()
    fig.savefig(OUT / "fig_p95.png", dpi=300)
    print(f"figuras em {OUT}: fig_bytes.png, fig_p95.png")


if __name__ == "__main__":
    main()
