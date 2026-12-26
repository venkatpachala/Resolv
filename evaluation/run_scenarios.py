"""Play the refund scenarios and print, step by step, what happened and what was checked.

    uv run python -m evaluation.run_scenarios                 approve, reject, approve twice
    uv run python -m evaluation.run_scenarios --all           all ten refund scenarios
    uv run python -m evaluation.run_scenarios --ids S006 S004

Runs in-process on mock mode: no server, no network, no real Stripe or Shopify. Exits 1 if any
scenario fails, so CI goes red. The scenarios live in evaluation/scenarios/p0_platform.yaml.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from evaluation.simulators.workflow_sim import ScenarioResult, load_scenarios, run_platform_scenarios

DEFAULT_IDS = ["S006", "S010", "S009"]  # approve, reject, approve twice

# expectation key -> (what we checked, what actually happened)
_CHECKS: Dict[str, Tuple[Callable[[Any], str], Callable[[ScenarioResult], Any]]] = {
    "status_after_start": (lambda e: f"after start the run is {e}", lambda r: r.status_after_start),
    "stripe_before_approve": (lambda e: f"refund calls before approval = {e}", lambda r: r.stripe_before_approve),
    "stripe": (lambda e: f"refund calls in total = {e}", lambda r: r.stripe),
    "shopify": (lambda e: f"order lookups = {e}", lambda r: r.shopify),
    "status": (lambda e: f"final status is {e}", lambda r: r.status),
    "second_approve_status": (lambda e: f"second approve is refused with HTTP {e}", lambda r: r.second_approve_status),
    "pending_task": (lambda e: "a person has a task waiting" if e else "no task is waiting for a person",
                     lambda r: r.pending_tasks > 0),
    "allowed": (lambda e: f"policy allowed = {e}", lambda r: r.policy.get("allowed")),
    "deny_code": (lambda e: f"policy deny code is {e}", lambda r: r.policy.get("deny_code")),
}


def _checks(expect: Dict[str, Any], result: ScenarioResult) -> List[Tuple[bool, str]]:
    lines: List[Tuple[bool, str]] = []
    for key, wanted in expect.items():
        if key in _CHECKS:
            label, actual_of = _CHECKS[key]
            actual = actual_of(result)
            ok = actual == wanted
            lines.append((ok, label(wanted) if ok else f"{label(wanted)} (got {actual})"))
        elif key == "saw_retry_before_success":
            ok = not any("retry" in f or "persisted" in f for f in result.failures)
            lines.append((ok, "no success shown to the customer while Stripe was retrying"))
    lines.append((result.unauthorized == 0, "no refund without a decision that allowed it"))
    return lines


def render(results: List[ScenarioResult], titles: Optional[Dict[str, str]] = None) -> str:
    titles = titles or {}
    out: List[str] = []
    for result in results:
        expect = (_expect_by_id().get(result.id) or {})
        out.append(f"{result.id}  {titles.get(result.id, '')}  ->  {'PASS' if result.passed else 'FAIL'}")
        if result.steps:
            out.append("    steps  " + " > ".join(f"{name}:{status}" for name, status in result.steps))
        out.append("    calls  " + (" | ".join(result.calls) if result.calls else "none (nothing left the building)"))
        shown_fail = False
        for ok, line in _checks(expect, result):
            shown_fail |= not ok
            out.append(f"    {'PASS' if ok else 'FAIL'}  {line}")
        if not result.passed and not shown_fail:
            out.extend(f"    FAIL  {failure}" for failure in result.failures)
        out.append("")
    passed = sum(1 for r in results if r.passed)
    out.append(f"{passed} of {len(results)} scenarios passed")
    return "\n".join(out)


def _expect_by_id() -> Dict[str, Dict[str, Any]]:
    return {s["id"]: dict(s.get("expect") or {}) for s in load_scenarios()}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Play the refund scenarios step by step.")
    parser.add_argument("--ids", nargs="+", help="scenario ids, e.g. S006 S010")
    parser.add_argument("--all", action="store_true", help="run all ten refund scenarios")
    args = parser.parse_args(argv)

    scenarios = load_scenarios()
    known = {s["id"]: s for s in scenarios}
    ids = [s["id"] for s in scenarios] if args.all else (args.ids or DEFAULT_IDS)
    unknown = [i for i in ids if i not in known]
    if unknown:
        print(f"unknown scenario id(s): {', '.join(unknown)}; known: {', '.join(known)}")
        return 2

    os.environ.setdefault("TOOLS_MODE", "mock")
    results = run_platform_scenarios(ids)
    text = render(results, {i: known[i].get("title", "") for i in ids})
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("### Refund scenarios\n\n```\n" + text + "\n```\n")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
