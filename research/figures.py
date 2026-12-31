#!/usr/bin/env python3
"""As figuras do artigo, feitas a partir dos CSV do repositório (não dos números do PDF).

    uv run --group research python research/figures.py

Lê runs.csv, summary.csv e compare.csv (escritos pelo analysis.py) e escreve, com a largura de
uma coluna do template IEEE (3,5 polegadas, 300 dpi):
  fig_variantes.png  esquema: os pedidos que cada variante faz para mostrar a lista
  fig_bytes.png      kB recebidos por ecrã, nos dois ecrãs
  fig_p95.png        o p95 de B e de C, cada um dos dois cenários principais na sua escala: cada
                     execução, a média e o IC a 95% da média (A está fora do eixo, escrito no topo)
  fig_diferenca.png  a diferença de p95 entre C e B, em %, com o IC a 95%, em cada cenário
  fig_carga.png      o p95 das quatro variantes com 1, 10 e 50 utilizadores (escalas logarítmicas)
Cada variante tem sempre a mesma cor e o mesmo marcador: lê-se também a preto e branco.
"""

import argparse
import csv
import io
import random
import statistics
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from plan import H3_RANGE, MAIN, RESULTS, SCENARIOS  # noqa: E402

STYLE = {  # cor e marcador de cada variante
    "A": ("#257de0", "s", "A · REST"),
    "B": ("#f47230", "o", "B · dedicada"),
    "C": ("#00a888", "^", "C · GraphQL"),
    "C0": ("#6a4ce2", "D", "C0 · sem opt."),
}
INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
WIDTH = 3.5
plt.rcParams.update(
    {
        "font.size": 8,
        "axes.edgecolor": MUTED,
        "axes.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": MUTED,
        "ytick.color": INK,
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 8,
        "axes.titlesize": 8,
        "axes.titlelocation": "left",
        "axes.labelcolor": INK,
        "text.color": INK,
    }
)


def pt(value, decimals=0):
    """Número à portuguesa: 25 802 · 3,4."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def read(folder, name):
    with (folder / name).open() as f:
        return list(csv.DictReader(f))


def save(fig, folder, name):
    """Escreve a figura só se a imagem mudou.

    A compressão do PNG depende do processador: noutro computador, os mesmos píxeis dão outros
    bytes, e o git mostrava como alterada uma figura igual.
    """
    buffer = io.BytesIO()
    fig.savefig(buffer, dpi=300)
    plt.close(fig)
    path = folder / name
    if path.exists():
        with Image.open(path) as old, Image.open(buffer) as new:
            if np.array_equal(np.asarray(old), np.asarray(new)):
                return
    path.write_bytes(buffer.getvalue())


def mean_ci(values, seed=42):
    """A média e o seu IC a 95% (bootstrap, 10 000 reamostragens)."""
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(10_000))
    return statistics.fmean(values), means[250], means[9_749]


def fig_variants(folder):
    """Um diagrama de sequência por variante: SPA em cima, API em baixo, o tempo para a direita."""
    fig, axes = plt.subplots(3, 1, figsize=(WIDTH, 2.5), layout="constrained")
    panels = [
        ("A", "21 pedidos, em duas idas ao servidor", [1, *[5.35 + 0.28 * i for i in range(20)]]),
        ("B", "1 pedido a um endpoint feito para o ecrã", [1]),
        ("C", "1 pedido com a query do ecrã", [1]),
    ]
    notes = {
        "A": [(1.55, "encomendas\n(cliente = número)"), (11.1, "20 × cliente\n(o nome)")],
        "B": [(1.55, "encomendas, clientes e viaturas:\nos campos que o servidor escolheu")],
        "C": [(1.55, "encomendas, clientes e viaturas:\nos campos que o cliente pediu")],
    }
    for ax, (variant, title, requests) in zip(axes, panels, strict=True):
        color = STYLE[variant][0]
        for y, label in ((1, "SPA"), (0, "API")):
            ax.plot([0.4, 13.1], [y, y], color=MUTED, lw=0.8)
            ax.text(0.25, y, label, ha="right", va="center", size=7.5)
        for x in requests:
            down = {"arrowstyle": "-|>", "color": color, "lw": 0.9, "mutation_scale": 5}
            ax.annotate("", (x, 0), (x, 1), arrowprops=down)
            ax.annotate("", (x + 0.16, 1), (x + 0.16, 0), arrowprops=down | {"ls": ":"})
        for x, text in notes[variant]:
            ax.text(x, 0.5, text, va="center", size=6.5, linespacing=1.15)
        ax.set_title(f"{variant} · {title}")
        ax.set_xlim(-0.6, 13.5)
        ax.set_ylim(-0.15, 1.15)
        ax.axis("off")
    save(fig, folder, "fig_variantes.png")


def fig_bytes(folder, summary):
    fig, axes = plt.subplots(
        2, 1, figsize=(WIDTH, 2.5), height_ratios=(4, 3), sharex=True, layout="constrained"
    )
    panels = [("lista-10", "Lista (20 encomendas)"), ("detalhe-10", "Detalhe (1 encomenda)")]
    top = max(int(s["bytes_per_screen"]) for s in summary) / 1024
    for ax, (scenario, title) in zip(axes, panels, strict=True):
        rows = [s for s in summary if s["scenario"] == scenario]
        kb = [int(s["bytes_per_screen"]) / 1024 for s in rows]
        colors = [STYLE[s["variant"]][0] for s in rows]
        ax.barh([STYLE[s["variant"]][2] for s in rows], kb, color=colors, height=0.6)
        for i, value in enumerate(kb):
            ax.text(value + top * 0.015, i, pt(value, 1), va="center")
        ax.invert_yaxis()
        ax.set_title(title)
        ax.tick_params(axis="y", length=0)
    axes[1].set_xlim(0, top * 1.12)
    axes[1].set_xlabel("kB recebidos por ecrã")
    save(fig, folder, "fig_bytes.png")


def fig_p95(folder, runs, summary):
    fig, axes = plt.subplots(2, 1, figsize=(WIDTH, 2.9), layout="constrained")
    rng = random.Random(1)  # só para afastar na vertical os pontos sobrepostos
    for ax, scenario in zip(axes, MAIN, strict=True):
        for i, variant in enumerate(("B", "C")):
            color, marker, _ = STYLE[variant]
            p95 = [
                float(r["p95_ms"])
                for r in runs
                if (r["scenario"], r["variant"]) == (scenario, variant)
            ]
            ys = [i + 0.22 + rng.uniform(-0.09, 0.09) for _ in p95]
            ax.scatter(p95, ys, s=9, color=color, alpha=0.55, marker=marker, linewidths=0)
            mean, low, high = mean_ci(p95)
            ax.plot([low, high], [i - 0.12] * 2, color=INK, lw=1.4, solid_capstyle="butt")
            ax.plot(mean, i - 0.12, marker=marker, color=color, mec=INK, mew=0.7, ms=5.5)
            ax.annotate(pt(mean), (mean, i - 0.12), (0, 5), textcoords="offset points", ha="center")
        a = next(s for s in summary if (s["scenario"], s["variant"]) == (scenario, "A"))
        ax.set_title(
            f"{SCENARIOS[scenario].vus} utilizadores (A: {pt(float(a['p95_ms']))} ms, fora do eixo)"
        )
        ax.set_yticks([0, 1], [STYLE["B"][2], STYLE["C"][2]])
        ax.set_ylim(1.5, -0.6)
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.margins(x=0.08)
        ax.xaxis.set_major_formatter(lambda x, _: pt(x))
    axes[1].set_xlabel("p95 do ecrã (ms); cada painel tem a sua escala")
    save(fig, folder, "fig_p95.png")


def fig_difference(folder, comparisons):
    labels = {
        "lista-1": "Lista, 1 utilizador",
        "lista-10": "Lista, 10 utilizadores",
        "lista-50": "Lista, 50 utilizadores",
        "detalhe-10": "Detalhe, 10 utilizadores",
    }
    rows = {c["scenario"]: c for c in comparisons if (c["variant"], c["vs"]) == ("C", "B")}
    names = [n for n in labels if n in rows]
    fig, ax = plt.subplots(figsize=(WIDTH, 2.0), layout="constrained")
    ax.axvspan(*H3_RANGE, color="#ececec", lw=0, zorder=0)
    ax.axvline(0, color=MUTED, lw=0.8, zorder=1)
    for i, name in enumerate(names):
        row = rows[name]
        mean, low, high = (float(row[k]) for k in ("p95_pct", "p95_pct_low", "p95_pct_high"))
        ax.plot([low, high], [i, i], color=INK, lw=1.4, zorder=2)
        ax.plot(mean, i, marker=STYLE["C"][1], color=STYLE["C"][0], mec=INK, mew=0.7, ms=6)
        ax.annotate(
            f"{mean:+.1f}".replace(".", ",").replace("-", "−") + " %",
            (mean, i),
            (0, 5),
            textcoords="offset points",
            ha="center",
        )
    ax.set_yticks(range(len(names)), [labels[n] for n in names])
    ax.set_ylim(len(names) - 0.5, -1.15)
    ax.text(sum(H3_RANGE) / 2, -1.08, "previsto (H3)", ha="center", va="top", color=MUTED, size=7)
    ax.tick_params(axis="y", length=0)
    ax.margins(x=0.1)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:+.0f}".replace("-", "−") if x else "0")
    ax.set_xlabel("p95 de C em relação ao de B (%)")
    save(fig, folder, "fig_diferenca.png")


def fig_load(folder, summary):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.5), layout="constrained")
    names = sorted(
        (n for n, s in SCENARIOS.items() if s.screen == "lista"), key=lambda n: SCENARIOS[n].vus
    )
    ends = {}
    for variant, (color, marker, _) in STYLE.items():
        points = [
            (SCENARIOS[s["scenario"]].vus, float(s["p95_ms"]))
            for n in names
            for s in summary
            if (s["scenario"], s["variant"]) == (n, variant)
        ]
        xs, ys = zip(*points, strict=True)
        ax.plot(xs, ys, color=color, marker=marker, ms=5, lw=1.5, mec="white", mew=0.6)
        ends[variant] = ys[-1]
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([1, 10, 50], ["1", "10", "50"])
    ax.minorticks_off()
    ax.yaxis.set_major_formatter(lambda y, _: pt(y))
    ax.set_xlim(0.85, 230)
    ax.grid(axis="y", color=GRID, lw=0.5)
    # B e C acabam quase no mesmo sítio: as etiquetas afastam-se para se lerem as duas.
    shift = {"B": 4, "C": -4} if ends["B"] >= ends["C"] else {"B": -4, "C": 4}
    for variant, y in ends.items():
        ax.annotate(
            STYLE[variant][2], (50, y), (7, shift.get(variant, 0)),
            textcoords="offset points", va="center",
        )  # fmt: skip
    ax.set_xlabel("utilizadores em simultâneo, sem pausa")
    ax.set_ylabel("p95 do ecrã da lista (ms)")
    save(fig, folder, "fig_carga.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    folder = parser.parse_args().results
    runs, summary = read(folder, "runs.csv"), read(folder, "summary.csv")
    fig_variants(folder)
    fig_bytes(folder, summary)
    fig_p95(folder, runs, summary)
    fig_load(folder, summary)
    if (folder / "compare.csv").exists():
        fig_difference(folder, read(folder, "compare.csv"))
    print(f"figuras em {folder}: " + ", ".join(sorted(p.name for p in folder.glob("fig_*.png"))))


if __name__ == "__main__":
    main()
