#!/usr/bin/env python3
"""Tudo com um comando: ambiente, dados, medição, CSV e figuras (Trabalho de Investigação).

    uv run --group research python research/reproduce.py --reps 5      # o rascunho, ≈ 25 min
    uv run --group research python research/reproduce.py --reps 20     # o artigo final
    uv run --group research python research/reproduce.py --reps 1 --vus 5 --warmup 3s \
        --duration 10s                                                  # ensaio, ≈ 1 min

Passos (cada um pode ser saltado com --skip-env / --skip-data / --skip-run):
  1. ambiente: docker compose -f compose.prod.yaml -f compose.research.yaml up --build -d --wait
  2. dados:    migrate, seed e seed_big dentro do contentor (idempotentes: correr duas vezes
               não duplica nada; o seed_big tem semente fixa, as mesmas encomendas em cada máquina)
  3. medição:  research/run.py (k6, as variantes intercaladas)
  4. análise:  research/analysis.py (CSV) e research/figures.py (figuras a partir dos CSV)
Requisitos: Docker Compose v2, uv e o k6 no PATH; um .env (cp .env.example .env).
"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
COMPOSE = ["docker", "compose", "-f", "compose.prod.yaml", "-f", "compose.research.yaml"]


def step(title, cmd):
    print(f"\n== {title}\n   $ {' '.join(cmd)}", flush=True)
    started = time.time()
    if subprocess.run(cmd, cwd=ROOT).returncode != 0:
        sys.exit(f"falhou: {title}")
    print(f"   ({time.time() - started:.0f} s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--variants", nargs="+", default=["A", "B", "C"])
    parser.add_argument("--base-url", default="http://localhost")
    parser.add_argument("--vus", default="50")
    parser.add_argument("--warmup", default="15s")
    parser.add_argument("--duration", default="60s")
    parser.add_argument("--skip-env", action="store_true", help="os contentores já estão a correr")
    parser.add_argument("--skip-data", action="store_true", help="os dados já estão carregados")
    parser.add_argument("--skip-run", action="store_true", help="só refazer CSV e figuras")
    args = parser.parse_args()

    if not (ROOT / ".env").exists():
        sys.exit("Falta o .env: cp .env.example .env")
    for tool in ("docker", "k6"):
        if shutil.which(tool) is None and not (
            tool == "docker" and args.skip_env and args.skip_data
        ):
            sys.exit(f"Não encontro o {tool} no PATH (ver research/README.md).")

    started = time.time()
    if not args.skip_env:
        step("ambiente", [*COMPOSE, "up", "--build", "-d", "--wait"])
    if not args.skip_data:
        for command in ("migrate", "seed", "seed_big"):
            step(
                f"dados: {command}",
                [*COMPOSE, "exec", "-T", "backend", "python", "manage.py", command],
            )
    if not args.skip_run:
        for old in (HERE / "results" / "raw").glob("*.json"):
            old.unlink()  # cada corrida começa limpa: os CSV só têm esta medição
        step(
            "medição (k6)",
            [sys.executable, str(HERE / "run.py"), "--reps", str(args.reps),
             "--base-url", args.base_url, "--vus", args.vus, "--warmup", args.warmup,
             "--duration", args.duration, "--variants", *args.variants],
        )  # fmt: skip
    step("análise: CSV", [sys.executable, str(HERE / "analysis.py")])
    step("figuras a partir dos CSV", [sys.executable, str(HERE / "figures.py")])
    print(f"\nfeito em {(time.time() - started) / 60:.1f} min · resultados em research/results/")


if __name__ == "__main__":
    main()
