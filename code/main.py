"""CampaignIQ entry point.

  python3 code/main.py --mode extract-constrained     # the submitted output.csv (no network, no key)
  python3 code/main.py --no-llm                       # safety CSV -> code/reports/safety_output.csv
  python3 code/main.py --out output.csv               # agent run (needs a credential)
  python3 code/main.py --samples --out reports/samples_output.csv
Rows are produced through the API layer (api/app.py) in-process, as AGENTS.md asks.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.settings import CODE_DIR, REPO_ROOT  # noqa: E402


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default=None, help="dataset dir (default: <repo>/dataset)")
    ap.add_argument("--out", default=None, help="CSV path (default: output.csv, or reports/safety_output.csv with --no-llm)")
    ap.add_argument("--mode", choices=("agent", "deterministic", "extract-constrained"), default=None,
                    help="extract-constrained: engine + validator with the cached two-pass LLM extraction "
                         "replayed as verified constraints, template narratives (the submitted output.csv); "
                         "deterministic: no constraints (same as --no-llm); agent: live LLM agent (needs a key)")
    ap.add_argument("--no-llm", action="store_true", help="deterministic plan with template narratives")
    ap.add_argument("--samples", action="store_true", help="run the 37 sample requests instead of the 500")
    ap.add_argument("--cases", default=None, help="comma-separated case IDs (subset run)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--concurrency", type=int, default=None, help="default: CONCURRENCY in code/.env, else 4")
    ap.add_argument("--resume", action="store_true", help="reuse finished cases from the run directory")
    ap.add_argument("--priority-from", default=None, metavar="RUN_ID",
                    help="run cases with money-moving text rules first, using that extraction run's results")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    import os
    if args.dataset:
        os.environ["DATASET_DIR"] = str(Path(args.dataset).resolve())
    from config.settings import env_int
    from runner.batch import run_batch
    mode = args.mode or ("deterministic" if args.no_llm else "agent")
    if mode == "agent":
        from config.settings import credentials_available
        if not credentials_available():
            print("No credential for the routed provider: set GEMINI_API_KEY in code/.env (or, with "
                  "LLM_PROVIDER=anthropic, ANTHROPIC_API_KEY). Use --no-llm for the deterministic plan.",
                  file=sys.stderr)
            return 2
    if args.out:
        out = Path(args.out)
        out = out if out.is_absolute() else (Path.cwd() / out)
    else:
        out = CODE_DIR / "reports" / "safety_output.csv" if mode == "deterministic" else REPO_ROOT / "output.csv"
    order = None
    if args.priority_from:
        from api import service
        from runner.priority import extracted_kinds
        from runner.priority import order as prio
        ids = args.cases.split(",") if args.cases else service.case_ids(args.samples)
        order = prio(ids, extracted_kinds(args.priority_from))
    summary = run_batch(order=order, mode=mode, samples=args.samples,
                        cases=args.cases.split(",") if args.cases else None, out=out, run_id=args.run_id,
                        concurrency=args.concurrency or env_int("CONCURRENCY", 4), resume=args.resume)
    print(summary.text())
    return 0 if summary.gate_failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
