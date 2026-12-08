"""Prepare a CSV, train the logistic baseline, and print the model id."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common import add_runtime_args, settings_from_args

from app.services.dataset_cache import DatasetCache
from app.services.dataset_service import DatasetService
from app.services.model_service import ModelService
from app.storage.database import session_scope


def main() -> int:
    parser = argparse.ArgumentParser(description="Train the VERITY logistic baseline.")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--dataset-id", default="cicids2017")
    parser.add_argument("--name", default="logistic_baseline")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--calibration", choices=["sigmoid", "isotonic"], default="sigmoid")
    add_runtime_args(parser)
    args = parser.parse_args()
    settings = settings_from_args(args)
    from app.data.pipeline import prepare_cicids2017

    prepared = prepare_cicids2017(
        Path(args.csv),
        seed=args.seed,
        train_fraction=settings.train_fraction,
        validation_fraction=settings.validation_fraction,
        max_bytes=settings.max_dataset_bytes,
        max_rows=settings.max_dataset_rows,
    )
    with session_scope(settings) as session:
        datasets = DatasetService(session, settings)
        dataset = datasets.register_prepared(
            prepared,
            dataset_id=args.dataset_id,
            name="CICIDS2017",
            source="local CSV",
            version=None,
        )
        models = ModelService(session, settings, DatasetCache())
        model = models.train(
            dataset_id=dataset.dataset_id,
            name=args.name,
            seed=args.seed,
            calibration=args.calibration,
        )
    print(
        json.dumps(
            {
                "dataset_id": dataset.dataset_id,
                "model_id": model.model_id,
                "version": model.version,
                "metrics": model.metrics,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
