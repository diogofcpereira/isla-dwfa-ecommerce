#!/usr/bin/env python3
"""Das execuções do k6 (results/raw/) para os CSV do artigo, com intervalos e veredictos.

    uv run python research/analysis.py

Escreve em research/results/:
  runs.csv      uma linha por execução
  summary.csv   uma linha por cenário e variante: médias das N execuções e desvio-padrão do p95
  compare.csv   as comparações do artigo: diferença de bytes e de p95, com o IC a 95%
  verdicts.csv  cada parte da hipótese em cada cenário, com os limiares do plan.py
  summary.md    os resultados em Markdown
A unidade de repetição é a execução: o p95 de cada uma é um número, e o intervalo de confiança é
o da diferença das médias desses p95 entre duas variantes (bootstrap percentílico, 10 000
reamostragens, semente 42). Só biblioteca-padrão.
"""

import argparse
import csv
import json
import random
import statistics
from pathlib import Path

from plan import (
    EQUIVALENT_BYTES,
    H3_RANGE,
    MIN_BYTES_REDUCTION,
    RESULTS,
    SCENARIOS,
    VARIANTS,
)

PAIRS = [("B", "A"), ("C", "A"), ("C", "B"), ("C0", "C")]  # (variante, contra quem)
RESAMPLES = 10_000


def load_runs(raw):
    runs = []
    for name, scenario in SCENARIOS.items():
        for variant in scenario.variants:
            for path in sorted((raw / name).glob(f"{variant}-*.json")):
                data = json.loads(path.read_text())
                m, cpu = data["metrics"], data["cpu"]
                screens = m["iterations"]["count"]
                runs.append(
                    {
                        "scenario": name,
                        "variant": variant,
                        "rep": int(path.stem.rsplit("-", 1)[1]),
                        "started": data["started"],
                        "screens": screens,
                        # O "rate" do k6 divide pela duração total, com o aquecimento; aqui
                        # divide-se só pela janela de medição.
                        "screens_per_s": round(screens / cpu["elapsed_s"], 2),
                        "bytes_per_screen": round(m["data_received"]["count"] / screens),
                        "requests_per_screen": round(m["http_reqs"]["count"] / screens, 2),
                        "p50_ms": round(m["group_duration"]["med"], 1),
                        "p95_ms": round(m["group_duration"]["p(95)"], 1),
                        "backend_cpu_ms": round(1000 * cpu["backend_cpu_s"] / screens, 1),
                        "db_cpu_ms": round(1000 * cpu["db_cpu_s"] / screens, 1),
                        "backend_cpu_pct": cpu["backend_cpu_pct"],
                        "db_cpu_pct": cpu["db_cpu_pct"],
                        "checks_ok": round(m["checks"]["rate"], 4),
                    }
                )
    return runs


def bootstrap(values, base, seed=42):
    """IC a 95% da diferença das médias (values − base), em ms e em % da média de base."""
    rng = random.Random(seed)
    ms, pct = [], []
    for _ in range(RESAMPLES):
        a = statistics.fmean(rng.choices(base, k=len(base)))
        d = statistics.fmean(rng.choices(values, k=len(values))) - a
        ms.append(d)
        pct.append(100 * d / a)
    ms.sort()
    pct.sort()
    low, high = int(0.025 * RESAMPLES), int(0.975 * RESAMPLES) - 1
    return ms[low], ms[high], pct[low], pct[high]


def summarise(runs):
    rows = []
    for name, scenario in SCENARIOS.items():
        for variant in scenario.variants:
            rs = [r for r in runs if (r["scenario"], r["variant"]) == (name, variant)]
            if not rs:
                continue
            p95 = [r["p95_ms"] for r in rs]

            def mean(key, digits=1, rs=rs):
                return round(statistics.fmean(r[key] for r in rs), digits)

            rows.append(
                {
                    "scenario": name,
                    "variant": variant,
                    "runs": len(rs),
                    "screens": sum(r["screens"] for r in rs),
                    "bytes_per_screen": round(statistics.fmean(r["bytes_per_screen"] for r in rs)),
                    "requests_per_screen": mean("requests_per_screen"),
                    "p50_ms": mean("p50_ms"),
                    "p95_ms": mean("p95_ms"),
                    "p95_sd_ms": round(statistics.stdev(p95), 1) if len(p95) > 1 else 0.0,
                    "screens_per_s": mean("screens_per_s", 2),
                    "backend_cpu_ms": mean("backend_cpu_ms"),
                    "db_cpu_ms": mean("db_cpu_ms"),
                    "backend_cpu_pct": mean("backend_cpu_pct"),
                    "db_cpu_pct": mean("db_cpu_pct"),
                }
            )
    # A espera: que parte da mediana sob carga não existe com um só utilizador.
    alone = {r["variant"]: r["p50_ms"] for r in rows if r["scenario"] == "lista-1"}
    for r in rows:
        known = SCENARIOS[r["scenario"]].screen == "lista" and r["variant"] in alone
        r["wait_pct"] = round(100 * (1 - alone[r["variant"]] / r["p50_ms"]), 1) if known else ""
    return rows


def compare(runs):
    rows = []
    for name in SCENARIOS:
        by = {v: [r for r in runs if (r["scenario"], r["variant"]) == (name, v)] for v in VARIANTS}
        for variant, base in PAIRS:
            if min(len(by[variant]), len(by[base])) < 2:
                continue  # com uma execução não há intervalo
            v_bytes, b_bytes = (
                statistics.fmean(r["bytes_per_screen"] for r in by[x]) for x in (variant, base)
            )
            v_p95, b_p95 = ([r["p95_ms"] for r in by[x]] for x in (variant, base))
            diff = statistics.fmean(v_p95) - statistics.fmean(b_p95)
            ms_low, ms_high, pct_low, pct_high = bootstrap(v_p95, b_p95)
            rows.append(
                {
                    "scenario": name,
                    "variant": variant,
                    "vs": base,
                    "bytes_pct": round(100 * (v_bytes / b_bytes - 1), 1),
                    "p95_ms": round(diff, 1),
                    "p95_ms_low": round(ms_low, 1),
                    "p95_ms_high": round(ms_high, 1),
                    "p95_pct": round(100 * diff / statistics.fmean(b_p95), 1),
                    "p95_pct_low": round(pct_low, 1),
                    "p95_pct_high": round(pct_high, 1),
                }
            )
    return rows


def judge(comparisons):
    """Aplica os limiares, fixados antes da corrida, a cada cenário."""
    by = {(c["scenario"], c["variant"], c["vs"]): c for c in comparisons}
    low, high = H3_RANGE
    rows = []
    for name in SCENARIOS:
        ca, cb = by.get((name, "C", "A")), by.get((name, "C", "B"))
        if not (ca and cb):
            continue
        ci = "[{p95_pct_low}; {p95_pct_high}]"
        rules = [
            ("H1", ca["bytes_pct"], "", ca["bytes_pct"] <= -MIN_BYTES_REDUCTION),
            ("EQ", cb["bytes_pct"], "", abs(cb["bytes_pct"]) < EQUIVALENT_BYTES),
            ("H2", ca["p95_pct"], ci.format(**ca), ca["p95_ms_high"] < 0),
            (
                "H3",
                cb["p95_pct"],
                ci.format(**cb),
                cb["p95_ms_low"] > 0 and low <= cb["p95_pct"] <= high,
            ),
        ]
        for part, value, interval, holds in rules:
            rows.append(
                {
                    "scenario": name,
                    "part": part,
                    "value_pct": value,
                    "ci95_pct": interval,
                    "holds": "sim" if holds else "não",
                }
            )
    return rows


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def markdown(summary, comparisons, verdicts):
    lines = [
        "| Cenário | Variante | N | Bytes/ecrã | p50 (ms) | p95 (ms) ± dp | Ecrãs/s |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in summary:
        lines.append(
            f"| {s['scenario']} | {s['variant']} · {VARIANTS[s['variant']]} | {s['runs']} "
            f"| {s['bytes_per_screen']} | {s['p50_ms']} | {s['p95_ms']} ± {s['p95_sd_ms']} "
            f"| {s['screens_per_s']} |"
        )
    if comparisons:
        lines += [
            "",
            "| Cenário | Comparação | Bytes | Δ p95 | IC a 95% da Δ p95 |",
            "|---|---|---|---|---|",
        ]
        for c in comparisons:
            lines.append(
                f"| {c['scenario']} | {c['variant']} contra {c['vs']} | {c['bytes_pct']:+}% "
                f"| {c['p95_pct']:+}% | [{c['p95_pct_low']:+}%; {c['p95_pct_high']:+}%] |"
            )
        lines += ["", "| Cenário | H1 | Bytes C ≈ B | H2 | H3 |", "|---|---|---|---|---|"]
        for name in dict.fromkeys(v["scenario"] for v in verdicts):
            cells = [v["holds"] for v in verdicts if v["scenario"] == name]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    out = parser.parse_args().results
    runs = load_runs(out / "raw")
    if not runs:
        raise SystemExit(f"Sem execuções em {out / 'raw'}: corre primeiro research/run.py")
    failed = [r for r in runs if r["checks_ok"] < 1]
    for r in failed:
        print(f"ATENÇÃO: respostas erradas em {r['scenario']} {r['variant']}-{r['rep']:02d}")
    summary, comparisons = summarise(runs), compare(runs)
    verdicts = judge(comparisons)
    write_csv(out / "runs.csv", runs)
    write_csv(out / "summary.csv", summary)
    if comparisons:
        write_csv(out / "compare.csv", comparisons)
        write_csv(out / "verdicts.csv", verdicts)
    text = markdown(summary, comparisons, verdicts)
    (out / "summary.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
