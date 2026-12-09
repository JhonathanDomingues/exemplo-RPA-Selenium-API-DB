"""Executa um comando real e exporta a saída do terminal como SVG (rich).

Uso:
    python scripts/render_terminal.py --out docs/pytest.svg --title "pytest -q" -- pytest -q
    python scripts/render_terminal.py --json-logs --out docs/rpa-run.svg \
        --title "python -m rpa run" -- python -m rpa run

Com --json-logs, cada linha JSON do robô vira uma linha colorida
(hora, nível, evento e campos), mais legível do que o JSON cru.
Nada é desenhado à mão: o SVG é a saída do comando executado.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from rich.console import Console
from rich.text import Text

LEVEL_STYLE = {"info": "green", "warning": "yellow", "error": "bold red", "debug": "dim"}
HIDDEN = {"ts", "level", "logger", "event", "exc"}


def format_json_line(line: str) -> Text:
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        return Text(line)
    t = Text()
    t.append(rec.get("ts", "")[11:19] + " ", style="dim")
    level = rec.get("level", "info")
    t.append(f"{level.upper():<7}", style=LEVEL_STYLE.get(level, ""))
    t.append(f"{rec.get('logger', ''):<11} ", style="cyan")
    t.append(rec.get("event", ""), style="bold")
    for k, v in rec.items():
        if k not in HIDDEN:
            t.append(f" {k}=", style="magenta")
            t.append(str(v))
    return t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default=None)
    ap.add_argument("--json-logs", action="store_true")
    ap.add_argument("--width", type=int, default=120)
    ap.add_argument("--tail", type=int, default=0, help="mantém só as últimas N linhas")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        ap.error("informe o comando depois de --")

    # Pede cores ao comando (pytest respeita FORCE_COLOR) e converte os códigos ANSI com rich.
    proc = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "FORCE_COLOR": "1"})
    lines = (proc.stdout + proc.stderr).rstrip("\n").splitlines()
    if args.tail:
        lines = lines[-args.tail :]

    console = Console(record=True, width=args.width, force_terminal=True, color_system="truecolor")
    console.print(Text("$ " + " ".join(cmd), style="bold #7aa2f7"))
    for line in lines:
        if args.json_logs:
            console.print(format_json_line(line), soft_wrap=False, overflow="fold")
        else:
            console.print(Text.from_ansi(line))
    console.print(Text(f"(exit {proc.returncode})", style="dim"))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    console.save_svg(args.out, title=args.title or " ".join(cmd))
    print(f"SVG salvo em {args.out} (exit {proc.returncode})", file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
