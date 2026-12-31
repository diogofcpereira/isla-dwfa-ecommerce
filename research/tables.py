#!/usr/bin/env python3
"""As tabelas e os números do artigo, gerados a partir dos CSV e postos no próprio .tex.

    uv run python research/tables.py                          # paper/generated/
    uv run python research/tables.py --into paper/artigo.tex  # e atualiza o artigo

Lê research/results/*.csv e escreve em paper/generated/ as tabelas (tab_*.tex) e numeros.tex: os
números citados no texto, como macros (\\PncDezC é o p95 de C com 10 utilizadores). Com --into,
troca no artigo tudo o que está entre "% <gerado:NOME>" e "% </gerado:NOME>" pelo ficheiro com
esse nome. Nenhum número do PDF é escrito à mão: uma corrida nova atualiza as tabelas e o texto.
"""

import argparse
import csv
import re
from pathlib import Path

from plan import RESULTS, ROOT

OUT = ROOT / "paper" / "generated"
NAMES = {
    "A": "A (REST)",
    "B": "B (dedicada)",
    "C": "C (GraphQL)",
    "C0": "C0 (sem opt.)",
}
VARIANT = {"A": "A", "B": "B", "C": "C", "C0": "Czero"}  # nos nomes das macros só há letras
SCENARIO = {"lista-1": "Um", "lista-10": "Dez", "lista-50": "Cinq", "detalhe-10": "Det"}
SCENARIO_LABEL = {
    "lista-1": "Lista, 1 ut.",
    "lista-10": "Lista, 10 ut.",
    "lista-50": "Lista, 50 ut.",
    "detalhe-10": "Detalhe, 10 ut.",
}
PRE = [
    ("antes", "Antes (\\texttt{annotate})"),
    ("subquery", "Total por subquery"),
    ("indice", "+ índice"),
]
PARTS = {"H1": "HipUm", "EQ": "Equiv", "H2": "HipDois", "H3": "HipTres"}


def num(value, decimals=0):
    """Número à portuguesa: vírgula decimal e espaço fino nos milhares (7\\,761,0)."""
    text = f"{float(value):,.{decimals}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("-")
    return text.replace(",", "\\,").replace(".", ",").replace("-", "$-$")


def signed(value, decimals=1):
    return ("+" if float(value) > 0 else "") + num(value, decimals)


def tabular(columns, header, rows):
    return (
        f"\\renewcommand{{\\arraystretch}}{{1.15}}\n"
        f"\\begin{{tabular}}{{{columns}}}\n\\hline\n{header} \\\\\n\\hline\n"
        + "\n".join(row if row.endswith("\\hline") else row + " \\\\" for row in rows)
        + "\n\\hline\n\\end{tabular}\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--into", type=Path, help="o artigo a atualizar")
    args = parser.parse_args()

    def read(name):
        with (args.results / name).open() as f:
            return list(csv.DictReader(f))

    pre = {r["step"]: r for r in read("pre.csv")}
    summary = {(r["scenario"], r["variant"]): r for r in read("summary.csv")}
    comparisons = {(r["scenario"], r["variant"], r["vs"]): r for r in read("compare.csv")}
    verdicts = {(r["scenario"], r["part"]): r["holds"] == "sim" for r in read("verdicts.csv")}
    profile = {(r["screen"], r["variant"]): r for r in read("queries.csv")}
    loc = {r["variant"]: r for r in read("loc.csv")}
    files = {}

    # Tabela: a pré-condição
    files["tab_pre"] = tabular(
        "@{}lrrrr@{}",
        "Passo & SQL & BD & Mediana & p95",
        [
            f"{label} & {pre[k]['queries']} & {num(pre[k]['db_ms'], 1)} "
            f"& {num(pre[k]['median_ms'], 1)} & {num(pre[k]['p95_ms'], 1)}"
            for k, label in PRE
        ],
    )

    # Tabela: o que cada ecrã custa, sem depender da carga
    rows = []
    for screen, scenario in (("lista", "lista-1"), ("detalhe", "detalhe-10")):
        if rows:
            rows[-1] += " \\\\\n\\hline"
        rows.append(
            f"\\multicolumn{{7}}{{@{{}}l}}{{\\textit{{Ecrã {'da' if screen == 'lista' else 'do'} "
            f"{screen}}}}}"
        )
        for (s, v), p in profile.items():
            if s == screen:
                k6 = summary[scenario, v]
                rows.append(
                    f"{NAMES[v]} & {num(p['requests'], 0 if screen == 'lista' else 1)} "
                    f"& {num(p['queries'], 0)} & {num(int(k6['bytes_per_screen']) / 1024, 1)} "
                    f"& {num(p['db_ms'])} & {num(p['python_ms'])} "
                    f"& {num(float(k6['backend_cpu_ms']) + float(k6['db_cpu_ms']))}"
                )
    files["tab_ecra"] = tabular(
        "@{}lrrrrrr@{}", "Variante & Ped. & SQL & kB & BD & Python & CPU", rows
    )

    # Tabela: os dois cenários principais, com o mesmo peso
    rows = []
    for scenario, users in (("lista-10", 10), ("lista-50", 50)):
        if rows:
            rows[-1] += " \\\\\n\\hline"
        rows.append(f"\\multicolumn{{6}}{{@{{}}l}}{{\\textit{{{users} utilizadores}}}}")
        for v in NAMES:
            s = summary[scenario, v]
            rows.append(
                f"{NAMES[v]} & {num(s['p50_ms'])} & {num(s['p95_ms'])} $\\pm$ "
                f"{num(s['p95_sd_ms'])} & {num(s['screens_per_s'], 1)} "
                f"& {num(s['backend_cpu_pct'])} & {num(s['db_cpu_pct'])}"
            )
    files["tab_carga"] = tabular(
        "@{}lrrrrr@{}",
        "Variante & p50 & p95 $\\pm$ dp & Ecrãs/s & \\%\\,API & \\%\\,BD",
        rows,
    )

    # Tabela: as diferenças de p95, com o intervalo de confiança
    rows = []
    for scenario, label in SCENARIO_LABEL.items():
        for v, base in (("C", "A"), ("C", "B"), ("C0", "C")):
            c = comparisons.get((scenario, v, base))
            if c:
                rows.append(
                    f"{label} & {v} $-$ {base} & {signed(c['p95_ms'], 0)} "
                    f"& {signed(c['p95_pct'])} & [{signed(c['p95_pct_low'])}; "
                    f"{signed(c['p95_pct_high'])}]"
                )
                label = ""
    files["tab_diferencas"] = tabular(
        "@{}llrrr@{}", "Cenário & Dif. & ms & \\% & IC a 95\\,\\% (\\%)", rows
    )

    # Tabela: a hipótese, parte a parte
    text = {
        "H1": "H1: C recebe $\\geq$ 50\\,\\% menos bytes do que A",
        "EQ": "Bytes de C e B equivalentes ($<$ 10\\,\\%)",
        "H2": "H2: p95 de C abaixo do de A",
        "H3": "H3: p95 de C 5 a 20\\,\\% acima do de B",
    }
    order = ("lista-10", "lista-50", "detalhe-10")
    files["tab_hipotese"] = tabular(
        "@{}lccc@{}",
        "Parte da hipótese & 10 ut. & 50 ut. & Detalhe",
        [
            f"{label} & " + " & ".join("sim" if verdicts[s, part] else "não" for s in order)
            for part, label in text.items()
        ],
    )

    # Os números do texto
    macros = {
        "NRuns": summary["lista-10", "A"]["runs"],
        "NEncomendas": num(profile["lista", "A"]["orders_in_db"]),
        "NEcras": num(sum(int(s["screens"]) for s in summary.values())),
        "NExecucoes": num(sum(int(s["runs"]) for s in summary.values())),
        "PreFator": num(float(pre["antes"]["median_ms"]) / float(pre["indice"]["median_ms"]), 1),
    }
    for key, _ in PRE:
        macros[f"Pre{key.capitalize()}BD"] = num(pre[key]["db_ms"], 1)
        macros[f"Pre{key.capitalize()}Med"] = num(pre[key]["median_ms"], 1)
    for (screen, v), p in profile.items():
        x = {"lista": "Lista", "detalhe": "Det"}[screen] + VARIANT[v]
        k6 = summary["lista-1" if screen == "lista" else "detalhe-10", v]
        macros[f"Req{x}"] = num(p["requests"], 0 if screen == "lista" else 1)
        macros[f"Q{x}"] = num(p["queries"], 0)
        macros[f"BD{x}"] = num(p["db_ms"], 0)
        macros[f"Py{x}"] = num(p["python_ms"], 0)
        macros[f"kB{x}"] = num(int(k6["bytes_per_screen"]) / 1024, 1)
        macros[f"Json{x}"] = num(int(p["json_bytes"]) / 1024, 1)
        macros[f"Cpu{x}"] = num(float(k6["backend_cpu_ms"]) + float(k6["db_cpu_ms"]))
    for (scenario, v), s in summary.items():
        x = SCENARIO[scenario] + VARIANT[v]
        macros[f"Med{x}"] = num(s["p50_ms"])
        macros[f"Pnc{x}"] = num(s["p95_ms"])
        macros[f"Dp{x}"] = num(s["p95_sd_ms"])
        macros[f"Ecr{x}"] = num(s["screens_per_s"], 1)
        macros[f"UtilApi{x}"] = num(s["backend_cpu_pct"])
        macros[f"UtilBD{x}"] = num(s["db_cpu_pct"])
        macros[f"CpuBD{x}"] = num(s["db_cpu_ms"], 1)
        # Lei de Little: débito × tempo do ecrã tem de dar, mais ou menos, os utilizadores.
        macros[f"Little{x}"] = num(float(s["screens_per_s"]) * float(s["p50_ms"]) / 1000)
        if s["wait_pct"]:
            macros[f"Espera{x}"] = num(s["wait_pct"])
    for (scenario, v, base), c in comparisons.items():
        x = f"{SCENARIO[scenario]}{VARIANT[v]}vs{VARIANT[base]}"
        macros[f"Bytes{x}"] = num(abs(float(c["bytes_pct"])), 1)
        macros[f"Dif{x}"] = num(abs(float(c["p95_pct"])), 1)
        macros[f"Dms{x}"] = num(abs(float(c["p95_ms"])))
        macros[f"Sentido{x}"] = "acima" if float(c["p95_ms"]) > 0 else "abaixo"
        macros[f"IC{x}"] = f"[{signed(c['p95_pct_low'])}; {signed(c['p95_pct_high'])}]"
        crosses = float(c["p95_ms_low"]) <= 0 <= float(c["p95_ms_high"])
        macros[f"Signif{x}"] = "não significativa" if crosses else "significativa"
        macros[f"Razao{x}"] = num(
            float(summary[scenario, v]["p95_ms"]) / float(summary[scenario, base]["p95_ms"]), 1
        )
    for (scenario, part), holds in verdicts.items():
        macros[f"{PARTS[part]}{SCENARIO[scenario]}"] = "confirma-se" if holds else "não se confirma"
    for v in ("B", "C"):
        macros[f"Loc{v}Lista"] = loc[v]["lista"]
        macros[f"Loc{v}Det"] = loc[v]["detalhe"]
    files["numeros"] = "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in macros.items())

    args.out.mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        head = "% Gerado por research/tables.py a partir de research/results/. Não editar à mão.\n"
        (args.out / f"{name}.tex").write_text(head + body)
    print(f"em {args.out}: {', '.join(sorted(files))} ({len(macros)} números)")

    if args.into:
        paper = args.into.read_text()
        used = set(re.findall(r"\\([A-Za-z]+)", re.sub(r"\\newcommand\{\\\w+\}", "", paper)))
        # No artigo ficam só as macros que o texto usa; numeros.tex tem-nas todas.
        files["numeros"] = "".join(
            line for line in files["numeros"].splitlines(keepends=True)
            if re.match(r"\\newcommand\{\\(\w+)\}", line)[1] in used
        )  # fmt: skip
        for name, body in files.items():
            block = re.compile(rf"(% <gerado:{name}>\n).*?(% </gerado:{name}>)", re.S)
            paper, found = block.subn(lambda m, body=body: m[1] + body + m[2], paper)
            if found != 1:
                print(f"  aviso: {args.into.name} tem {found} blocos gerado:{name}")
        args.into.write_text(paper)
        print(f"{args.into} atualizado: {len(used & set(macros))} números usados no texto")


if __name__ == "__main__":
    main()
