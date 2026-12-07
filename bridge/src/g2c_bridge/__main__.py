"""Command line entry point: ``g2c-bridge --ipc-dir <game>/.../Mods/G2C_Companions/ipc``."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import anthropic

from .brain import Brain, ClaudeBrain, EchoBrain
from .config import ConfigError, Settings
from .mailbox import Mailbox
from .runner import Runner

log = logging.getLogger("g2c_bridge")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="g2c-bridge", description=__doc__)
    parser.add_argument(
        "--ipc-dir",
        type=Path,
        help="the mod's ipc folder (default: the G2C_IPC_DIR environment variable)",
    )
    parser.add_argument("--dry-run", action="store_true", help="answer without calling the Claude API")
    parser.add_argument("--once", action="store_true", help="handle the pending messages and exit")
    parser.add_argument("--interval", type=float, default=0.5, help="seconds between polls (default: 0.5)")
    parser.add_argument("--verbose", action="store_true", help="log debug messages")
    return parser


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    ipc_dir = args.ipc_dir or (Path(env["G2C_IPC_DIR"]) if env.get("G2C_IPC_DIR") else None)
    if ipc_dir is None or not ipc_dir.is_dir():
        log.error("ipc folder not found: pass --ipc-dir or set G2C_IPC_DIR to the mod's ipc folder")
        return 2
    if not 0.05 <= args.interval <= 60:
        log.error("--interval must be between 0.05 and 60 seconds")
        return 2

    brain: Brain
    if args.dry_run:
        brain = EchoBrain()
    else:
        try:
            settings = Settings.from_env(env)
        except ConfigError as error:
            log.error("%s", error)
            return 2
        brain = ClaudeBrain(anthropic.Anthropic(), settings)
        log.info("model %s, effort %s", settings.model, settings.effort)

    runner = Runner(Mailbox(ipc_dir, skip_existing=not args.once), brain)
    if args.once:
        runner.step()
        return 0

    log.info("watching %s (Ctrl+C to stop)", ipc_dir)
    try:
        runner.run(args.interval)
    except KeyboardInterrupt:
        log.info("stopped")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through main() in the tests
    sys.exit(main())
