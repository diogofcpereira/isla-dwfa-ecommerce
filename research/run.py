#!/usr/bin/env python3
"""Corre o k6 para cada variante, N vezes, intercalando as variantes (A, B, C, A, B, C, ...).

    uv run python research/run.py --reps 20                       # o artigo final
    uv run python research/run.py --reps 5 --variants A B         # o rascunho
    uv run python research/run.py --reps 1 --duration 10s --warmup 3s --vus 5   # ensaio

Cada execução escreve research/results/raw/<VARIANTE>-<rep>.json (o resumo do k6). Intercalar
as variantes espalha por todas elas o que mudar na máquina durante a sessão (outra aplicação,
aquecimento do portátil): se se medisse A vinte vezes e só depois B, essa deriva caía toda
numa variante. Só biblioteca-padrão; o k6 tem de estar no PATH.
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "k6" / "screen.js"
RAW = HERE / "results" / "raw"


def run_once(variant, rep, args):
    out = RAW / f"{variant}-{rep:02d}.json"
    cmd = [
        "k6", "run", "--quiet", str(SCRIPT),
        "-e", f"VARIANT={variant}", "-e", f"BASE_URL={args.base_url}",
        "-e", f"VUS={args.vus}", "-e", f"WARMUP={args.warmup}",
        "-e", f"DURATION={args.duration}", "-e", f"PAGE={args.page}",
        "-e", f"OUT={out}",
    ]  # fmt: skip
    for attempt in (1, 2):
        result = subprocess.run(cmd, capture_output=True, text=True)
        if out.exists() and result.returncode in (0, 99):  # 99 = um limiar falhou
            print(f"  {result.stdout.strip()}")
            return
        if "429" in result.stderr + result.stdout and attempt == 1:
            print("  login com HTTP 429 (limite da Ficha 03): espero 60 s e repito")
            time.sleep(60)
            continue
        sys.exit(f"k6 falhou em {variant}-{rep}:\n{result.stdout}\n{result.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variants", nargs="+", default=["A", "B", "C"])
    parser.add_argument("--reps", type=int, default=20)
    parser.add_argument("--base-url", default="http://localhost")
    parser.add_argument("--vus", type=int, default=50)
    parser.add_argument("--warmup", default="15s")
    parser.add_argument("--duration", default="60s")
    parser.add_argument("--page", type=int, default=50)
    parser.add_argument("--pause", type=float, default=5, help="segundos entre execuções")
    args = parser.parse_args()

    if shutil.which("k6") is None:
        sys.exit("Não encontro o k6 no PATH: https://grafana.com/docs/k6/latest/set-up/")
    RAW.mkdir(parents=True, exist_ok=True)
    (HERE / "results" / "run-config.json").write_text(json.dumps(vars(args), indent=1))
    started = time.time()
    for rep in range(1, args.reps + 1):
        print(f"repetição {rep}/{args.reps}")
        for variant in args.variants:
            run_once(variant, rep, args)
            time.sleep(args.pause)
    print(f"feito em {(time.time() - started) / 60:.1f} min · agora: research/analysis.py")


if __name__ == "__main__":
    main()
