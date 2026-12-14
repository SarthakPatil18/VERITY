"""Compare two exported VERITY experiment JSON files on a shared cohort."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.evaluation.comparison import compare_experiments


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run paired statistical comparison between two exported VERITY experiments."
    )
    parser.add_argument("--baseline", required=True, help="Path to baseline experiment JSON.")
    parser.add_argument("--candidate", required=True, help="Path to candidate experiment JSON.")
    parser.add_argument("--n-bootstrap", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default=None, help="Output JSON path (stdout if omitted).")
    args = parser.parse_args()

    exp_a = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    exp_b = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
    result = compare_experiments(exp_a, exp_b, n_bootstrap=args.n_bootstrap, seed=args.seed)
    text = json.dumps(result, indent=2)
    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
