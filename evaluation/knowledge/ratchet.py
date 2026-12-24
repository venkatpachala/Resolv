"""Ratchet for the knowledge eval: retrieval quality may only stay equal or improve.

thresholds.json holds the best numbers reached so far, each with the direction
that counts as better. A run that is worse on any locked number fails.

    uv run --frozen python -m evaluation.knowledge.ratchet            # check
    uv run --frozen python -m evaluation.knowledge.ratchet --update   # check, then raise improved numbers
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
THRESHOLDS = HERE / "thresholds.json"
LABEL = "ratchet-check"
EPS = 1e-9


def load_thresholds(path: Path = THRESHOLDS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _value(summary: dict, key: str):
    group, metric = key.split(".", 1)
    return summary.get(group, {}).get(metric)


def check(summary: dict, thresholds: dict) -> list[str]:
    """One message per locked number that got worse or is missing; empty means pass."""
    failures = []
    for key, lock in thresholds["metrics"].items():
        got = _value(summary, key)
        best = lock["value"]
        if got is None:
            failures.append(f"{key}: missing from this run (locked at {best:.2f})")
            continue
        worse = got < best - EPS if lock["better"] == "higher" else got > best + EPS
        if worse:
            failures.append(f"{key}: {best:.2f} -> {got:.2f} ({lock['better']} is better)")
    return failures


def raised(summary: dict, thresholds: dict) -> dict:
    """A copy of thresholds with every improved number moved up to this run. Never lowers."""
    out = json.loads(json.dumps(thresholds))
    for key, lock in out["metrics"].items():
        got = _value(summary, key)
        if got is None:
            continue
        better = got > lock["value"] + EPS if lock["better"] == "higher" else got < lock["value"] - EPS
        if better:
            lock["value"] = got
    return out


def run_summary() -> dict:
    """Run the live retrieval eval in its own process (it swaps DATABASE_URL) and return its summary."""
    subprocess.run(
        [sys.executable, "-m", "evaluation.knowledge.run_live_retrieval", "--label", LABEL],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    report = json.loads((ROOT / "artifacts" / "knowledge-eval" / f"{LABEL}.json").read_text(encoding="utf-8"))
    return report["summary"]


def _table(summary: dict, thresholds: dict) -> None:
    print(f"{'metric':36} {'locked':>7} {'now':>7}  result")
    for key, lock in thresholds["metrics"].items():
        got = _value(summary, key)
        if got is None:
            print(f"{key:36} {lock['value']:>7.2f} {'-':>7}  MISSING")
            continue
        delta = got - lock["value"]
        good = delta > EPS if lock["better"] == "higher" else delta < -EPS
        bad = delta < -EPS if lock["better"] == "higher" else delta > EPS
        print(f"{key:36} {lock['value']:>7.2f} {got:>7.2f}  {'WORSE' if bad else 'better' if good else 'same'}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--update", action="store_true", help="raise thresholds.json to any improved numbers")
    args = p.parse_args()
    thresholds = load_thresholds()
    summary = run_summary()
    _table(summary, thresholds)
    failures = check(summary, thresholds)
    if failures:
        print("\nFAIL: retrieval got worse:\n  " + "\n  ".join(failures))
        return 1
    if args.update:
        new = raised(summary, thresholds)
        if new != thresholds:
            new["updated"] = date.today().isoformat()
            THRESHOLDS.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
            print("\nthresholds.json raised to this run's better numbers")
    print("\nPASS: no locked number got worse")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
