"""Write one stored experiment as JSON. The database row is not modified."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common import add_runtime_args, settings_from_args

from app.agents.explanation.generator import ExplanationGenerator
from app.evaluation.export import export_document
from app.integrations.llm.provider import build_explanation_provider
from app.services.dataset_cache import DatasetCache
from app.services.experiment_service import ExperimentService
from app.services.investigation_service import InvestigationService
from app.storage.database import session_scope


def main() -> int:
    parser = argparse.ArgumentParser(description="Export one stored VERITY experiment.")
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument(
        "--output",
        default=None,
        help="File path. Omit to write the JSON to stdout.",
    )
    add_runtime_args(parser)
    args = parser.parse_args()
    settings = settings_from_args(args)
    with session_scope(settings) as session:
        cache = DatasetCache()
        explainer = ExplanationGenerator(build_explanation_provider(settings))
        investigations = InvestigationService(session, settings, cache, explainer)
        service = ExperimentService(session, settings, cache, investigations)
        document = export_document(service.get(args.experiment_id))
    text = json.dumps(document, indent=2)
    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
