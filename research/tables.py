#!/usr/bin/env python3
"""As tabelas e os números do artigo, gerados a partir dos resultados do repositório.

    uv run python research/tables.py

Lê research/results/ (pre-*.txt do measure.py, summary.csv, compare.csv e queries.csv) e
escreve em paper/generated/:
  tab_pre.tex       — Tabela I: a pré-condição (antes, subquery, índice)
  tab_variantes.tex — Tabela II: as variantes (pedidos, queries, kB, p50, p95, ecrãs/s)
  numeros.tex       — os números citados no texto, como macros LaTeX (\\kBA, \\pNoveCincoC, ...)
Assim nenhum número do PDF é copiado à mão: uma corrida nova muda as tabelas e o texto.
"""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
OUT = HERE.parent / "paper" / "generated"
SUFFIX = {"A": "A", "B": "B", "C": "C", "C0": "Czero"}
NAMES = {"A": "A (REST)", "B": "B (dedicada)", "C": "C (GraphQL)"}
PRE = [
    ("antes", "Antes (\\texttt{annotate})"),
    ("subquery", "Total por subquery"),
    ("indice", "+ índice"),
]


def num(value, decimals=1):
    """Número à portuguesa: vírgula decimal e espaço fino nos milhares (7\\,761,0)."""
    text = f"{float(value):,.{decimals}f}"
    return text.replace(",", "\\,").replace(".", ",").replace("-", "$-$")


def read_csv(name):
    with (RESULTS / name).open() as f:
        return list(csv.DictReader(f))


def read_pre(name):
    """A última linha do measure.py: | `GET …` | gestor | queries | ms BD | mediana | p95 |."""
    line = (RESULTS / f"pre-{name}.txt").read_text().strip().splitlines()[-1]
    cells = [c.strip() for c in line.strip("|").split("|")]
    queries, db_ms, median, p95 = cells[2:6]
    return {"queries": int(queries), "db": float(db_ms), "median": float(median), "p95": float(p95)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pre = {key: read_pre(key) for key, _ in PRE}
    summary = {row["variant"]: row for row in read_csv("summary.csv")}
    compare = {(row["variant"], row["vs"]): row for row in read_csv("compare.csv")}
    queries = {row["variant"]: int(row["queries_per_screen"]) for row in read_csv("queries.csv")}

    rows = [
        f"{label} & {pre[key]['queries']} & {num(pre[key]['db'])} & {num(pre[key]['median'])} "
        f"& {num(pre[key]['p95'])} \\\\"
        for key, label in PRE
    ]
    (OUT / "tab_pre.tex").write_text(
        "\\begin{tabular}{@{}lrrrr@{}}\n\\toprule\n"
        "Passo & SQL & BD & Mediana & p95 \\\\\n\\midrule\n"
        + "\n".join(rows)
        + "\n\\bottomrule\n\\end{tabular}\n"
    )

    variants = [v for v in ("A", "B", "C") if v in summary]
    rows = []
    for v in variants:
        s = summary[v]
        rows.append(
            f"{NAMES[v]} & {num(s['requests_per_screen'], 0)} & {queries[v]} "
            f"& {num(int(s['bytes_per_screen']) / 1024)} & {num(s['p50_ms_mean'], 0)} "
            f"& {num(s['p95_ms_mean'], 0)} $\\pm$ {num(s['p95_ms_sd'], 0)} "
            f"& {num(s['screens_per_s'])} \\\\"
        )
    (OUT / "tab_variantes.tex").write_text(
        "\\begin{tabular}{@{}lrrrrrr@{}}\n\\toprule\n"
        "Variante & Ped. & SQL & kB & p50 & p95 $\\pm$ dp & Ecrãs/s \\\\\n"
        "\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n"
    )

    macros = {
        "NRuns": summary[variants[0]]["runs"],
        "PreFator": num(pre["antes"]["median"] / pre["indice"]["median"]),
    }
    for key, _ in PRE:
        k = key.capitalize()
        macros[f"Pre{k}BD"] = num(pre[key]["db"])
        macros[f"Pre{k}Med"] = num(pre[key]["median"])
        macros[f"Pre{k}Pnc"] = num(pre[key]["p95"])
    for v, q in queries.items():
        macros[f"Q{SUFFIX[v]}"] = str(q)
    for v in variants:
        s, x = summary[v], SUFFIX[v]
        macros[f"kB{x}"] = num(int(s["bytes_per_screen"]) / 1024)
        macros[f"Req{x}"] = num(s["requests_per_screen"], 0)
        macros[f"pCinquenta{x}"] = num(s["p50_ms_mean"], 0)
        macros[f"pNoveCinco{x}"] = num(s["p95_ms_mean"], 0)
        macros[f"dp{x}"] = num(s["p95_ms_sd"], 0)
        macros[f"Ecras{x}"] = num(s["screens_per_s"])
    if "A" in summary and "B" in summary:
        ratio = float(summary["A"]["p95_ms_mean"]) / float(summary["B"]["p95_ms_mean"])
        macros["RazaoAB"] = num(ratio)
    for (v, base), c in compare.items():
        x = f"{SUFFIX[v]}vs{SUFFIX[base]}"
        macros[f"Bytes{x}"] = num(abs(float(c["bytes_change_pct"])))
        macros[f"Pnc{x}"] = num(abs(float(c["p95_diff_pct"])))
        macros[f"Dms{x}"] = num(abs(float(c["p95_diff_ms"])), 0)
        macros[f"IC{x}"] = f"[{num(c['ci95_low_ms'], 0)};\\ {num(c['ci95_high_ms'], 0)}]"
    lines = ["% Gerado por research/tables.py a partir de research/results/. Não editar à mão."]
    lines += [f"\\newcommand{{\\{name}}}{{{value}}}" for name, value in macros.items()]
    (OUT / "numeros.tex").write_text("\n".join(lines) + "\n")
    print(f"em {OUT}: tab_pre.tex, tab_variantes.tex, numeros.tex ({len(macros)} números)")


if __name__ == "__main__":
    main()
