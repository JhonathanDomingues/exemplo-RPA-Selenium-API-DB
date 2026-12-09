"""CLI do robô.

    python -m rpa            # uma coleta e sai (o mesmo que `python -m rpa run`)
    python -m rpa serve      # runner HTTP na porta 9000
"""
from __future__ import annotations

import argparse
import logging
import sys

from .config import RobotConfig
from .logs import setup_logging


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m rpa", description="Robô coletor de books.toscrape.com")
    sub = ap.add_subparsers(dest="cmd")
    run_p = sub.add_parser("run", help="executa uma coleta e sai")
    run_p.add_argument("--max-pages", type=int, default=None, help="sobrescreve MAX_PAGES")
    serve_p = sub.add_parser("serve", help="sobe o runner HTTP")
    serve_p.add_argument("--host", default="0.0.0.0")
    serve_p.add_argument("--port", type=int, default=9000)
    args = ap.parse_args(argv)

    setup_logging()
    if args.cmd == "serve":
        import uvicorn

        from .runner import create_runner_app

        uvicorn.run(create_runner_app(), host=args.host, port=args.port, log_config=None)
        return 0

    from .robot import Robot, RobotError

    cfg = RobotConfig.from_env().with_overrides(max_pages=getattr(args, "max_pages", None))
    try:
        Robot(cfg).run()
    except RobotError:
        return 1
    except Exception:
        logging.getLogger("rpa").exception("erro fatal")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
