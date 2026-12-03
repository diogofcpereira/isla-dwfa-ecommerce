#!/usr/bin/env python3
"""Lê os resumos do k6 (research/results/raw/*.json) e escreve as tabelas e as figuras.

    uv run python research/analysis.py

Escreve em research/results/:
  runs.csv     — uma linha por execução (variante, repetição, bytes e pedidos por ecrã, p50, p95)
  summary.csv  — uma linha por variante (médias e desvios-padrão das N execuções)
  compare.csv  — cada variante contra A e contra B: redução de bytes e diferença de p95, com
                 o intervalo de confiança a 95% por bootstrap (10 000 reamostragens, semente 42)
  summary.md   — as mesmas tabelas em Markdown, para colar no artigo ou no README
As figuras do PDF saem destes CSV, com research/figures.py.

A unidade de repetição é a execução (75 s, 50 VUs): o p95 de cada execução é um número, e o
intervalo de confiança é o da diferença das médias desses p95 entre duas variantes.
"""

import csv
import json
import random
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "results" / "raw"
OUT = HERE / "results"
M = "{scenario:measure}"
ORDER = ["A", "B", "C", "C0"]
NAMES = {
    "A": "A · REST por recursos",
    "B": "B · REST dedicada",
    "C": "C · GraphQL",
    "C0": "C sem optimizer",
}


def load_runs():
    runs = []
    for path in sorted(RAW.glob("*.json")):
        variant, rep = path.stem.rsplit("-", 1)
        metrics = json.loads(path.read_text())["metrics"]

        def value(name, key, metrics=metrics):
            return metrics[f"{name}{M}"]["values"][key]

        iterations = value("iterations", "count")
        runs.append(
            {
                "variant": variant,
                "rep": int(rep),
                "screens": iterations,
                "screens_per_s": round(value("iterations", "rate"), 2),
                "bytes_per_screen": round(value("data_received", "count") / iterations),
                "requests_per_screen": round(value("http_reqs", "count") / iterations, 2),
                "p50_ms": round(value("group_duration", "med"), 1),
                "p95_ms": round(value("group_duration", "p(95)"), 1),
                "checks_ok": round(value("checks", "rate"), 4),
            }
        )
    return runs


def bootstrap_diff(a, b, n=10_000, seed=42):
    """IC a 95% da diferença das médias (b − a), reamostrando as execuções de cada lado."""
    rng = random.Random(seed)
    diffs = sorted(
        statistics.fmean(rng.choices(b, k=len(b))) - statistics.fmean(rng.choices(a, k=len(a)))
        for _ in range(n)
    )
    return diffs[int(0.025 * n)], diffs[int(0.975 * n) - 1]


def sd(values):
    return statistics.stdev(values) if len(values) > 1 else 0.0


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    runs = load_runs()
    if not runs:
        raise SystemExit(f"Sem resultados em {RAW}: corre primeiro research/run.py")
    write_csv(OUT / "runs.csv", runs)
    variants = [v for v in ORDER if any(r["variant"] == v for r in runs)]
    by = {v: [r for r in runs if r["variant"] == v] for v in variants}

    summary = []
    for v in variants:
        rs = by[v]
        p95 = [r["p95_ms"] for r in rs]
        summary.append(
            {
                "variant": v,
                "runs": len(rs),
                "bytes_per_screen": round(statistics.fmean(r["bytes_per_screen"] for r in rs)),
                "requests_per_screen": round(
                    statistics.fmean(r["requests_per_screen"] for r in rs), 1
                ),
                "p50_ms_mean": round(statistics.fmean(r["p50_ms"] for r in rs), 1),
                "p95_ms_mean": round(statistics.fmean(p95), 1),
                "p95_ms_sd": round(sd(p95), 1),
                "screens_per_s": round(statistics.fmean(r["screens_per_s"] for r in rs), 1),
            }
        )
    write_csv(OUT / "summary.csv", summary)

    compare = []
    for base in ("A", "B"):
        if base not in by:
            continue
        base_bytes = statistics.fmean(r["bytes_per_screen"] for r in by[base])
        base_p95 = [r["p95_ms"] for r in by[base]]
        for v in variants:
            if v == base:
                continue
            p95 = [r["p95_ms"] for r in by[v]]
            v_bytes = statistics.fmean(r["bytes_per_screen"] for r in by[v])
            diff = statistics.fmean(p95) - statistics.fmean(base_p95)
            enough = min(len(p95), len(base_p95)) > 1
            low, high = bootstrap_diff(base_p95, p95) if enough else (diff, diff)
            compare.append(
                {
                    "variant": v,
                    "vs": base,
                    "bytes_change_pct": round(100 * (v_bytes / base_bytes - 1), 1),
                    "p95_diff_ms": round(diff, 1),
                    "p95_diff_pct": round(100 * diff / statistics.fmean(base_p95), 1),
                    "ci95_low_ms": round(low, 1),
                    "ci95_high_ms": round(high, 1),
                }
            )
    if compare:
        write_csv(OUT / "compare.csv", compare)
    write_markdown(summary, compare)
    print((OUT / "summary.md").read_text())


def write_markdown(summary, compare):
    lines = [
        "| Variante | Execuções | Bytes/ecrã | Pedidos/ecrã | p50 (ms) | p95 (ms) média ± dp |",
        "|---|---|---|---|---|---|",
    ]
    for s in summary:
        lines.append(
            f"| {NAMES.get(s['variant'], s['variant'])} | {s['runs']} | {s['bytes_per_screen']} "
            f"| {s['requests_per_screen']} | {s['p50_ms_mean']} "
            f"| {s['p95_ms_mean']} ± {s['p95_ms_sd']} |"
        )
    if compare:
        lines += [
            "",
            "| Variante | Contra | Bytes | Δ p95 (ms) | Δ p95 (%) | IC 95% da Δ p95 (ms) |",
            "|---|---|---|---|---|---|",
        ]
        for c in compare:
            lines.append(
                f"| {c['variant']} | {c['vs']} | {c['bytes_change_pct']:+}% | "
                f"{c['p95_diff_ms']:+} | {c['p95_diff_pct']:+}% | "
                f"[{c['ci95_low_ms']}, {c['ci95_high_ms']}] |"
            )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
