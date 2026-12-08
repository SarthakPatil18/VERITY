"""Shared argument parsing for the research scripts."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402


def add_runtime_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--artifact-dir", default=None)
    parser.add_argument("--data-dir", default=None)


def settings_from_args(args: argparse.Namespace) -> Settings:
    kwargs: dict = {"auto_create_tables": True}
    if args.database_url:
        kwargs["database_url"] = args.database_url
    if args.artifact_dir:
        kwargs["artifact_dir"] = Path(args.artifact_dir)
    if args.data_dir:
        kwargs["data_dir"] = Path(args.data_dir)
    return Settings(**kwargs)
