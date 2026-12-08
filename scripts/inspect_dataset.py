"""Validate a CICIDS2017 CSV and print the preparation report as JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common import add_runtime_args, settings_from_args

from app.core.exceptions import DatasetValidationError
from app.data.pipeline import prepare_cicids2017


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a CICIDS2017 CSV or directory of CSVs.")
    parser.add_argument("--csv", required=True, help="CSV file or directory of CSV files.")
    parser.add_argument("--seed", type=int, default=42)
    add_runtime_args(parser)
    args = parser.parse_args()
    settings = settings_from_args(args)
    try:
        prepared = prepare_cicids2017(
            Path(args.csv),
            seed=args.seed,
            train_fraction=settings.train_fraction,
            validation_fraction=settings.validation_fraction,
            max_bytes=settings.max_dataset_bytes,
            max_rows=settings.max_dataset_rows,
        )
    except DatasetValidationError as exc:
        print(json.dumps({"error": exc.message, "report": exc.report}, indent=2))
        return 1
    print(json.dumps(prepared.metadata, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
