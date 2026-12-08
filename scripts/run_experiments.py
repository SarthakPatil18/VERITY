"""Run one or all experimental conditions on a prepared dataset and model."""

from __future__ import annotations

import argparse
import json
import sys

from common import add_runtime_args, settings_from_args

from app.agents.explanation.generator import ExplanationGenerator
from app.integrations.llm.provider import build_explanation_provider
from app.schemas.experiment import ExperimentCreateRequest
from app.services.dataset_cache import DatasetCache
from app.services.experiment_service import ExperimentService
from app.services.investigation_service import InvestigationService
from app.storage.database import session_scope

CONDITIONS = [
    "ml_baseline",
    "investigation_no_requery",
    "investigation_bounded_requery",
    "oracle_retrieval",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run VERITY experimental conditions.")
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--condition", choices=CONDITIONS, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--split", default="test", choices=["test", "validation"])
    parser.add_argument(
        "--allow-repeat",
        action="store_true",
        help="Store another run with the same configuration. The previous row is not modified.",
    )
    add_runtime_args(parser)
    args = parser.parse_args()
    settings = settings_from_args(args)
    conditions = [args.condition] if args.condition else CONDITIONS
    reports = []
    with session_scope(settings) as session:
        cache = DatasetCache()
        explainer = ExplanationGenerator(build_explanation_provider(settings))
        investigations = InvestigationService(session, settings, cache, explainer)
        service = ExperimentService(session, settings, cache, investigations)
        for condition in conditions:
            result = service.run(
                ExperimentCreateRequest(
                    name=f"{condition}-{args.seed}",
                    dataset_id=args.dataset_id,
                    model_id=args.model_id,
                    condition=condition,  # type: ignore[arg-type]
                    seed=args.seed,
                    split=args.split,  # type: ignore[arg-type]
                    limit=args.limit,
                    allow_repeat=args.allow_repeat,
                )
            )
            reports.append(result.model_dump(mode="json"))
    print(json.dumps(reports, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
