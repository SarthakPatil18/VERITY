"""Recompute holdout metrics for a stored model."""

from __future__ import annotations

import argparse
import sys

from common import add_runtime_args, settings_from_args

from app.services.dataset_cache import DatasetCache
from app.services.model_service import ModelService
from app.storage.database import session_scope


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a stored VERITY baseline.")
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--split", default="test", choices=["train", "validation", "test"])
    add_runtime_args(parser)
    args = parser.parse_args()
    settings = settings_from_args(args)
    with session_scope(settings) as session:
        report = ModelService(session, settings, DatasetCache()).evaluate(args.model_id, args.split)
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
