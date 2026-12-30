#!/usr/bin/env python3
"""Corre o k6: os cenários do plan.py, N vezes, com as variantes intercaladas.

    uv run python research/run.py                       # o artigo final: N = 20, ≈ 6 h
    uv run python research/run.py --only lista-10       # um cenário
    uv run python research/run.py --reps 1 --seconds 5 --results research/ensaio     # ensaio

Cada execução escreve <results>/raw/<cenário>/<variante>-<rep>.json: as métricas do k6 na janela
de medição e o CPU gasto pelos contentores. Se a corrida parar a meio (o portátil suspendeu, um
Ctrl+C), o mesmo comando continua onde ficou: as execuções já escritas não se repetem.

A ordem muda em cada repetição (os cenários e as variantes rodam uma posição): o que variar na
máquina ao longo da noite espalha-se por todas as variantes, e nenhuma corre sempre a seguir à
mesma. Só biblioteca-padrão; o k6 tem de estar no PATH.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import cpu
from plan import BASE_URL, HERE, PAGE, REPS, RESULTS, SCENARIOS

SCRIPT = HERE / "k6" / "screen.js"
MARK = "TI-MEASURE-START"


def rotate(items, n):
    items = list(items)
    n %= len(items)
    return items[n:] + items[:n]


def schedule(names, reps):
    """[(rep, cenário, variante)]: em cada repetição, a ordem roda uma posição."""
    return [
        (rep, name, variant)
        for rep in range(1, reps + 1)
        for name in rotate(names, rep - 1)
        for variant in rotate(SCENARIOS[name].variants, rep - 1)
    ]


def run_once(name, variant, out, containers, seconds):
    s = SCENARIOS[name]
    warmup, duration = (max(1, seconds // 3), seconds) if seconds else (s.warmup, s.duration)
    env = {
        "SCREEN": s.screen, "VARIANT": variant, "VUS": s.vus, "PAGE": PAGE, "BASE_URL": BASE_URL,
        "WARMUP": f"{warmup}s", "DURATION": f"{duration}s",
    }  # fmt: skip
    for attempt in (1, 2, 3):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "k6.json"
            cmd = ["k6", "run", "--quiet", "--log-format", "raw", str(SCRIPT)]
            cmd += ["-e", f"OUT={summary}"]
            for key, value in env.items():
                cmd += ["-e", f"{key}={value}"]
            started = datetime.now().astimezone().isoformat(timespec="seconds")
            before, log = None, []
            with (
                open(Path(tmp) / "stdout", "w+") as stdout,
                subprocess.Popen(cmd, stdout=stdout, stderr=subprocess.PIPE, text=True) as process,
            ):
                for line in process.stderr:
                    if MARK in line:
                        before = cpu.snapshot(containers)
                    else:
                        log.append(line)
                process.wait()
                after = cpu.snapshot(containers)
                stdout.seek(0)
                message = stdout.read().strip()
            if process.returncode in (0, 99) and summary.exists() and before:  # 99: um limiar
                metrics = json.loads(summary.read_text())["metrics"]
                data = {
                    "scenario": name, "variant": variant, "vus": s.vus, "warmup_s": warmup,
                    "duration_s": duration, "started": started, "cpu": cpu.spent(before, after),
                    "metrics": {
                        key.removesuffix("{scenario:measure}"): metric["values"]
                        for key, metric in sorted(metrics.items())
                        if key.endswith("{scenario:measure}")
                    },
                }  # fmt: skip
                out.parent.mkdir(parents=True, exist_ok=True)
                partial = out.with_suffix(".tmp")
                partial.write_text(json.dumps(data, indent=1) + "\n")
                partial.rename(out)  # só existe com o nome final se estiver completo
                return message, data
            text = "".join(log)
            if "429" in text and attempt < 3:
                print("    login com HTTP 429 (10 por minuto, Ficha 03): espero 60 s e repito")
                time.sleep(60)
                continue
            sys.exit(f"o k6 falhou em {name} {variant} (código {process.returncode}):\n{text}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", nargs="+", choices=SCENARIOS, help="só estes cenários")
    parser.add_argument("--reps", type=int, default=REPS)
    parser.add_argument("--seconds", type=int, help="ensaio: janela de medição curta")
    parser.add_argument("--pause", type=float, default=5, help="segundos entre execuções")
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--fresh", action="store_true", help="apaga as execuções anteriores")
    args = parser.parse_args()
    if shutil.which("k6") is None:
        sys.exit("Não encontro o k6 no PATH: https://grafana.com/docs/k6/latest/set-up/")

    raw = args.results.resolve() / "raw"
    if args.fresh and raw.exists():
        shutil.rmtree(raw)
    config_file = args.results.resolve() / "run-config.json"
    config = {
        "reps": args.reps, "seconds": args.seconds, "page": PAGE, "base_url": BASE_URL,
        "pause_s": args.pause,
        "scenarios": {k: vars(s) | {"variants": list(s.variants)} for k, s in SCENARIOS.items()},
        "k6": subprocess.run(["k6", "version"], capture_output=True, text=True).stdout.strip(),
    }  # fmt: skip
    if raw.exists() and any(raw.rglob("*.json")) and config_file.exists():
        old = json.loads(config_file.read_text())
        if (old.get("seconds"), old.get("scenarios")) != (args.seconds, config["scenarios"]):
            sys.exit("Há execuções de outra configuração em raw/: --fresh apaga-as.")
    raw.mkdir(parents=True, exist_ok=True)
    config_file.write_text(json.dumps(config, indent=1) + "\n")

    containers = cpu.container_ids()
    names = [n for n in SCENARIOS if not args.only or n in args.only]
    plan = schedule(names, args.reps)
    todo = [(r, n, v) for r, n, v in plan if not (raw / n / f"{v}-{r:02d}.json").exists()]
    print(f"{len(plan)} execuções no plano, {len(todo)} por fazer")
    started = time.time()
    for i, (rep, name, variant) in enumerate(todo, start=1):
        out = raw / name / f"{variant}-{rep:02d}.json"
        message, data = run_once(name, variant, out, containers, args.seconds)
        left = (time.time() - started) / i * (len(todo) - i) / 60
        checks = data["metrics"]["checks"]["rate"]
        warning = "" if checks == 1 else f" · ATENÇÃO: checks {checks:.4f}"
        print(
            f"[{i:3}/{len(todo)}] {name:10} {variant:2} rep {rep:02d} · {message}"
            f" · faltam ≈ {left:.0f} min{warning}",
            flush=True,
        )
        time.sleep(args.pause)
    print(f"feito em {(time.time() - started) / 60:.1f} min · a seguir: research/analysis.py")


if __name__ == "__main__":
    main()
