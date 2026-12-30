#!/usr/bin/env python3
"""Tudo com um comando: ambiente, dados, Tabela I, medições, CSV, figuras e tabelas do artigo.

    uv run --group research python research/reproduce.py             # o artigo final, ≈ 6 h 20
    uv run --group research python research/reproduce.py --ensaio    # as mesmas etapas, ≈ 7 min

Etapas:
  1. ambiente       docker compose (compose.prod.yaml + compose.research.yaml) up --build --wait
  2. dados          migrate, seed e seed_big no contentor, e VACUUM ANALYZE na base de dados
  3. pré-condição   precondition.py  → pre.csv (Tabela I, no mesmo ambiente das variantes)
  4. custo do ecrã  queries.py e loc.py  → queries.csv, loc.csv
  5. medições       run.py (k6)  → raw/
  6. resultados     analysis.py, figures.py e tables.py  → CSV, fig_*.png e paper/

Se parar a meio, o mesmo comando continua: as execuções do k6 já escritas não se repetem. Com
--fresh começa do zero; com --only-results só refaz a etapa 6, a partir do que está em raw/. O
ensaio escreve em research/ensaio/ (fora do git) e não toca nos resultados nem no artigo.
Requisitos: Docker Compose v2, uv, k6 no PATH e um .env (cp .env.example .env).
"""

import argparse
import shutil
import subprocess
import sys
import time

from plan import COMPOSE, HERE, RESULTS, ROOT

PAPER = ROOT / "paper" / "artigo.tex"


def step(title, *cmd):
    print(f"\n== {title}", flush=True)
    started = time.time()
    if subprocess.run([str(c) for c in cmd], cwd=ROOT).returncode != 0:
        sys.exit(f"falhou: {title}\n  {' '.join(str(c) for c in cmd)}")
    print(f"   ({time.time() - started:.0f} s)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ensaio", action="store_true", help="2 repetições curtas, ≈ 7 min")
    parser.add_argument("--fresh", action="store_true", help="apaga as execuções anteriores")
    parser.add_argument("--skip-env", action="store_true", help="ambiente e dados já prontos")
    parser.add_argument("--only-results", action="store_true", help="só CSV, figuras e tabelas")
    args = parser.parse_args()

    results = HERE / "ensaio" if args.ensaio else RESULTS
    where = ("--results", results)
    script = lambda name, *extra: (sys.executable, HERE / name, *extra, *where)  # noqa: E731
    started = time.time()

    if not args.only_results:
        if not (ROOT / ".env").exists():
            sys.exit("Falta o .env: cp .env.example .env")
        for tool in ("docker", "k6"):
            if shutil.which(tool) is None:
                sys.exit(f"Não encontro o {tool} no PATH (ver research/README.md).")
        if not args.skip_env:
            step("ambiente", *COMPOSE, "up", "--build", "-d", "--wait")
            for command in ("migrate", "seed", "seed_big"):
                manage = ("exec", "-T", "backend", "python", "manage.py", command)
                step(f"dados: {command}", *COMPOSE, *manage)
            # Sem isto, o autovacuum corria a meio das medições, por causa do UPDATE do seed_big.
            vacuum = 'psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "VACUUM ANALYZE"'
            step("dados: VACUUM ANALYZE", *COMPOSE, "exec", "-T", "db", "sh", "-c", vacuum)
        step("pré-condição (Tabela I)", *script("precondition.py"))
        step("custo de cada ecrã, sem carga", *script("queries.py"))
        step("linhas de código", *script("loc.py"))
        options = ["--reps", "2", "--seconds", "5", "--pause", "1"] if args.ensaio else []
        if args.fresh or args.ensaio:
            options.append("--fresh")
        step("medições (k6)", *script("run.py", *options))
    step("análise", *script("analysis.py"))
    step("figuras", *script("figures.py"))
    if args.ensaio:
        step("tabelas", *script("tables.py", "--out", results / "generated"))
    else:
        step("tabelas e números do artigo", *script("tables.py", "--into", PAPER))
    print(f"\nfeito em {(time.time() - started) / 60:.1f} min · resultados em {results}")


if __name__ == "__main__":
    main()
