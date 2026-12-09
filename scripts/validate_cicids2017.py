"""Read a CICIDS2017 directory and write the validation report. Does not train."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data.validation.cicids_report import (  # noqa: E402
    render_cicids_validation_markdown,
    validate_cicids2017,
)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Validate CICIDS2017 CSVs without modifying them.")
    parser.add_argument("--csv", default="data/cicids2017")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--json", default="docs/reports/cicids2017-dataset-validation.json")
    parser.add_argument("--markdown", default="docs/reports/cicids2017-dataset-validation.md")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = validate_cicids2017(
        Path(args.csv),
        data_dir=Path(args.data_dir),
        seed=args.seed,
    )
    json_path = Path(args.json)
    markdown_path = Path(args.markdown)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_cicids_validation_markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": report["status"],
                "dataset_valid": report["dataset_valid"],
                "json": str(json_path),
            }
        )
    )
    return 0 if report["dataset_valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
