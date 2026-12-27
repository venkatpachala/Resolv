"""Generate sanitized Phase4B summaries from preserved actual execution evidence."""

from __future__ import annotations
import ast, csv, hashlib, json, math, statistics, subprocess, xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "docs/backend-release/evidence/phase4b"
D = ROOT / "docs/backend-release"
P = ROOT / "artifacts/backend-release/phase4b"
BASE = "e001b387f4ef256be60418802d130b15a10e0365"


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def write(name, value):
    (E / name).write_text(json.dumps(value, indent=2, default=str) + "\n")


def percentile(values, p):
    values = sorted(values)
    return values[math.ceil(p * len(values)) - 1] if values else None


def main():
    inventory = []
    requests = []
    concurrency = []
    command_runs = []
    for manifest in sorted(E.glob("*commands.json")):
        data = read(manifest, [])
        if not isinstance(data, list):
            continue
        for row in data:
            if not isinstance(row, dict):
                continue
            command_runs.append(
                dict(
                    manifest=str(manifest.relative_to(ROOT)),
                    scope=row.get("scope", row.get("module", "unknown")),
                    exit_code=row.get("exit_code"),
                    seconds=row.get("seconds"),
                    status="PASS"
                    if row.get("exit_code") == 0
                    else "INCOMPLETE"
                    if row.get("exit_code") in (-15, 124)
                    else "FAIL",
                )
            )
    write("execution-run-inventory.json", command_runs)
    for path in sorted(E.glob("*/benchmark.json")):
        r = read(path)
        label = path.parent.name
        disposition = read(path.parent / "run-disposition.json", {})
        status = disposition.get("status", r.get("status", "INCOMPLETE"))
        inventory.append(
            dict(
                label=label,
                status=status,
                target=r["target"],
                actual_compiled_graph=r.get("actual_compiled_graph", False),
                code=r.get("runtime_code_mode"),
                samples=len(r.get("samples", [])),
                corpus_sha256=r.get("corpus_sha256"),
                source_hashes=r.get("source_hashes", {}),
                path=str(path.relative_to(ROOT)),
            )
        )
        for row in r.get("samples", []):
            requests.append(
                dict(
                    run=label,
                    target=r["target"],
                    run_status=status,
                    graph="compiled" if r.get("actual_compiled_graph") else "double",
                    operation=row["operation"],
                    phase=row["phase"],
                    status=row["status"],
                    wall_seconds=row["wall_seconds"],
                    cpu_seconds=row.get("process_cpu_seconds"),
                    rss_max_kib=row.get("rss_max_kib"),
                    statements=row["statements"],
                    transactions=row["transactions"],
                    checkouts=row["checkouts"],
                    connection_held_seconds=row.get("connection_held_seconds"),
                    stages=row.get("stages", {}),
                )
            )
        for group in r.get("concurrency", []):
            rows = group["samples"]
            times = [x["wall_seconds"] for x in rows]
            concurrency.append(
                dict(
                    run=label,
                    target=r["target"],
                    run_status=status,
                    graph="compiled" if r.get("actual_compiled_graph") else "double",
                    concurrency=group["concurrency"],
                    requests=len(rows),
                    errors=group["errors"],
                    throughput=group["successful_requests_per_second"],
                    p50_seconds=statistics.median(times),
                    p95_seconds=percentile(times, 0.95),
                    max_seconds=max(times),
                    mean_seconds=statistics.mean(times),
                    mean_sql=statistics.mean(x["statements"] for x in rows),
                    mean_transactions=statistics.mean(x["transactions"] for x in rows),
                    mean_checkouts=statistics.mean(x["checkouts"] for x in rows),
                )
            )
    write("benchmark-run-inventory.json", inventory)
    write("request-metrics.json", requests)
    write("concurrency-results.json", concurrency)
    for name, rows in [
        ("concurrency-results.csv", concurrency),
        (
            "request-metrics.csv",
            [{k: v for k, v in r.items() if k != "stages"} for r in requests],
        ),
    ]:
        if rows:
            with (E / name).open("w", newline="") as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]))
                out.writeheader()
                out.writerows(rows)
    candidates = [
        ("local", "exact-before", "exact-after"),
        ("local-pilot", "canonical-before", "canonical-after"),
        ("population", "exact-population-before", "exact-population-after"),
        ("population-pilot", "population-before", "population-after"),
        ("staging", "exact-before-staging", "exact-after-staging"),
    ]
    comparisons = []
    for target, before, after in candidates:
        a = read(E / before / "benchmark.json")
        b = read(E / after / "benchmark.json")
        if not a or not b or a.get("status") != "PASS" or b.get("status") != "PASS":
            continue
        assert a.get("corpus_sha256") == b.get("corpus_sha256"), (
            "Only identical corpora may be paired"
        )
        for operation in sorted(a["summary"].keys() & b["summary"].keys()):
            comparisons.append(
                dict(
                    environment=target,
                    before_run=before,
                    after_run=after,
                    operation=operation,
                    before=a["summary"][operation],
                    after=b["summary"][operation],
                    corpus_sha256=a.get("corpus_sha256"),
                )
            )
    write("before-after.json", comparisons)
    # JUnit bodies stay private; publish only statuses, names and measured times.
    xml = next(
        (
            p
            for p in [
                P / "final-review-pytest.xml",
                P / "postrestart-pytest.xml",
                P / "owner-review-pytest.xml",
            ]
            if p.exists()
        ),
        P / "owner-review-pytest.xml",
    )
    if xml.exists():
        root = ET.parse(xml).getroot()
        cases = []
        for case in root.iter("testcase"):
            status = (
                "FAIL"
                if case.find("failure") is not None or case.find("error") is not None
                else "SKIP"
                if case.find("skipped") is not None
                else "PASS"
            )
            cases.append(
                dict(
                    suite=case.attrib.get("classname"),
                    name=case.attrib["name"],
                    seconds=float(case.attrib.get("time", "0")),
                    status=status,
                )
            )
        write(
            "test-results.json",
            dict(
                total=len(cases),
                passed=sum(x["status"] == "PASS" for x in cases),
                failed=sum(x["status"] == "FAIL" for x in cases),
                skipped=sum(x["status"] == "SKIP" for x in cases),
                cases=cases,
            ),
        )
    failures = []
    for path in E.glob("*/results.json"):
        r = read(path)
        failures.append(
            dict(
                run=path.parent.name,
                status=r["status"],
                role=r.get("role"),
                target=r.get("target"),
                checks=r.get("checks", {}),
                failure_locations=r.get("failure_locations", []),
            )
        )
    write("failure-injection-results.json", failures)
    # Source/docs inventory excludes private artifacts, preexisting runtime DB and frontend.
    changed = (
        subprocess.check_output(
            ["git", "diff", "--name-only", BASE], cwd=ROOT, text=True
        ).splitlines()
        + subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, text=True
        ).splitlines()
    )
    paths = sorted(
        set(
            p
            for p in changed
            if not p.startswith(
                ("artifacts/", "web/", "data/", "docs/backend-release/evidence/")
            )
            and (ROOT / p).is_file()
        )
    )

    rows = []
    for r in comparisons:
        if r["operation"] not in {
            "new_conversation",
            "existing_conversation",
            "inbox",
            "policy_question",
        }:
            continue
        a, b = r["before"], r["after"]
        rows.append(
            f"| {r['environment']} | {r['operation']} | {a['warm_samples']}/{b['warm_samples']} | {a['p50_seconds']:.3f} → {b['p50_seconds']:.3f} | {a['p95_seconds']:.3f} → {b['p95_seconds']:.3f} | {a['mean_sql_statements']:g} → {b['mean_sql_statements']:g} | {a['mean_transactions']:g} → {b['mean_transactions']:g} |"
        )
    report = (
        """# Phase4B performance results\n\nAll measurements use deterministic model/tool behavior, real persistence and the declared database role. Actual compiled-graph runs use real nodes/edges; graph doubles are separate. Paid inference, live provider/mail/financial execution and production capacity testing were not performed.\n\n| Environment | Operation | Warm N before/after | P50 seconds | Observed P95 seconds | Mean SQL | Mean transactions |\n|---|---|---:|---:|---:|---:|---:|\n"""
        + "\n".join(rows)
        + """\n\n`local`/`population` owner runs are the final sequential comparison when available. `local-pilot`/`population-pilot` are earlier completed experiments and retain their exact source hashes; some overlapped database qualification and predate the disconnect-cleanup correction. Do not promote them to final current-code measurements. `controlled-*` and first `resumed-*` connection-refused attempts remain failed; Docker/WSL recovery is recorded separately. Source versions and corpus hashes are explicit in benchmark-run-inventory.json.\n\nCold/first-use requests are separate from warm samples; no OS/database cache eviction is claimed. P95 is an observed small-sample order statistic, not a production tail guarantee. No P99 estimate is reported. Per-process CPU under concurrency includes concurrent process work and is not additive per-request CPU.\n\n## Architecture cost\n\nReusing the validated turn capability removes repeated reads. Final message/case/interaction/receipt persistence uses one short transaction rather than separate commits. However, fresh tenant, credential, capability, case, verification and lease fencing add SQL statements and locks; the measured latency can increase even while transactions decrease. Tenant-GUC and remaining statement-timeout setup share one SQL statement to avoid an extra round trip per transaction. These safety checks were not disabled to manufacture a faster benchmark.\n\nThe zero-threshold correctness fix allows the actual graph to reach grounded QA. An early actual-graph corpus mismatch correctly abstained and remains failed; subsequent matching-corpus results are separately identified. The actual graph and graph-double data must never be pooled as equivalent model quality.\n\n## Measurements and scope\n\nrequest-metrics.json/csv contain each sample's wall/process-CPU/SQL/transaction/checkouts/connection-hold measurements. Raw benchmark.json preserves stage timing, driver/commit/rollback/pool/ORM counters and normalized query fingerprints. Inclusive spans overlap and must not be summed; exclusive spans subtract nested work. Connection-hold sums can overlap concurrent requests and are not added to wall time.\n\nTurn hydration, queue wait, finalization/persistence, cleanup and graph spans are separately instrumented. Failure-injection results include isolated cleanup-stage profiles where collected; those whole-scenario profiles include fixture setup/assertion reads and are not combined with API-only latency. Non-executed stage measurements are unavailable, never fabricated zeros.\n\nSuccessful local concurrency runs use1/2/4/8 clients, five requests per client:5/10/20/40 requests per level. Error rates and successful requests per batch second are in concurrency-results.json. Process-local admission, database leases, two connections and zero overflow remain enabled. Queue/overload/timeout behavior is separately asserted. These are bounded ASGI runs, not internet-facing production capacity.\n\nPopulation fixtures contain300 additional cases with eight synthetic messages each, plus300 preexisting messages in each of three measured conversations. Inbox pages are100 by default, and bounded history remains six graph messages/twenty session projection messages. The benchmark preserves actual response pagination and persistence. This is a larger bounded fixture, not a claim about million-message tenants.\n\nThe final2–4s model-inclusive objective remains unmet on the laptop-to-Supabase path. Local sub-second fixture overhead cannot establish that objective remotely or with real inference. Additional short transactions, serial authority exchanges, transport/driver waits, colocated topology and provider behavior remain material limits.\n\n## Proposed colocated measurement — no provisioning performed\n\nThe accepted session-pooler endpoint is aws-1-eu-west-1.pooler.supabase.com:5432 (verify-full TLS, restricted resolv_app). Its regional subdomain indicates the existing Ireland/eu-west-1 deployment; no independent dashboard/control-plane region confirmation was available in this phase. Keep that limitation explicit. No region migration, new project, grant, schema or infrastructure change was made.\n\nAfter separate owner approval, place one persistent API process and one worker near that existing endpoint, initially with deterministic models/tools and notifications disabled. Retain two connections per process and zero overflow:2×(1 API+1 worker)=4 application connections. Heartbeats share those pools. Reserve separately approved diagnostic/admin headroom; an illustrative two-connection reserve totals6, not an assumption that the provider grants that budget. Verify the actual pooler/per-role limit before deployment; observed server max_connections is not available application headroom.\n\nMeasure the same frozen synthetic workload and corpus from laptop-to-staging, local PostgreSQL16, and the proposed nearby API/worker. Record fresh/pooled connectivity, driver/SQL/commit/rollback/acquisition/hold stages, request queueing, CPU, errors and frontend transport separately. Keep TLS certificate validation, transaction-local tenant/deadline context, restricted role, bounded workers/admission and conservative staging concurrency1/2. Start with one worker execution slot; do not increase pools to mask serial exchanges. Real model-inclusive work needs separate cost approval.\n\nRollback should stop admission, drain owned executions, preserve receipts/workflow/outbox checkpoints and return to the reviewed application revision without database rollback (no migration added). Do not replay ambiguous external actions; reconcile idempotency/provider state. A forced process loss requires lease expiry/recovery and fresh persisted authority. The accepted Phase4A revision contains the documented policy bug and remains unqualified for production; rollback is a controlled staging procedure, not a production release recommendation.\n\nNo colocated host was provisioned, deployed or billed. This proposal is the measurement scope for owner review before any Phase4C implementation or infrastructure action.\n"""
    )
    stage_rows = []
    for label in ["exact-after", "exact-graph", "exact-after-staging"]:
        for operation in ["new_conversation", "existing_conversation"]:
            subset = [
                r
                for r in requests
                if r["run"] == label
                and r["operation"] == operation
                and r["phase"] == "warm"
                and r["status"] == "PASS"
            ]
            names = (
                set().union(*(set(r["stages"]) for r in subset)) if subset else set()
            )
            for name in sorted(names):
                observed = [r["stages"][name] for r in subset if name in r["stages"]]
                stage_rows.append(
                    dict(
                        run=label,
                        operation=operation,
                        stage=name,
                        observed_requests=len(observed),
                        total_requests=len(subset),
                        mean_inclusive_seconds=statistics.mean(
                            x["inclusive_seconds"] for x in observed
                        ),
                        mean_exclusive_seconds=statistics.mean(
                            x["exclusive_seconds"] for x in observed
                        ),
                        mean_calls=statistics.mean(x["calls"] for x in observed),
                    )
                )
    write("stage-metrics.json", stage_rows)
    if stage_rows:
        with (E / "stage-metrics.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(stage_rows[0]))
            writer.writeheader()
            writer.writerows(stage_rows)
    selected = {
        "db.execute",
        "pool.acquire",
        "db.commit",
        "db.rollback",
        "turn.context_hydration",
        "turn.queue_wait",
        "turn.begin_finalization",
        "turn.persistence",
        "turn.cleanup",
        "orchestration.compiled_graph",
    }
    report += "\n## Final measured request stages\n\nThese are per-request means from successful warm new-conversation samples. Inclusive spans nest and overlap; do not add them. Exclusive spans remove their instrumented children. Full existing-conversation and other stage records are in stage-metrics.csv.\n\n| Run | Stage | Observed N | Inclusive seconds | Exclusive seconds |\n|---|---|---:|---:|---:|\n"
    for row in stage_rows:
        if row["operation"] == "new_conversation" and row["stage"] in selected:
            report += f"| {row['run']} | {row['stage']} | {row['observed_requests']} | {row['mean_inclusive_seconds']:.4f} | {row['mean_exclusive_seconds']:.4f} |\n"
    report += "\nThe staging samples spend most recorded time in SQL execution/driver waits, pool acquisition and transaction calls. This does not isolate physical network delay from driver/pooler/server costs. Process CPU and high-water RSS are available in request-metrics.csv; RSS is process-wide, not per-request allocation.\n"
    cleanup = read(E / "cancellation-cleanup-profile" / "results.json", {})
    if cleanup.get("status") == "PASS":
        report += "\n## Supplemental native cancellation cleanup\n\nEach row is one injected synthetic cancellation with real PostgreSQL. `lease.release` measures the owner-conditional release transactions, including the capability lease outside `TurnExecution.close`. The smaller `turn.cleanup` span alone does not describe all resource-release cost. Fixture/assertion reads are included in whole-scenario profiles and are not mixed with API-only latency.\n\n| Case | Lease releases | Total measured lease-release seconds |\n|---|---:|---:|\n"
        for name, value in cleanup["checks"].items():
            stage = value["profile"]["stages"].get("lease.release")
            if stage:
                report += f"| {name} | {stage['calls']} | {stage['inclusive_seconds']:.5f} |\n"
    local = next(
        (
            r
            for r in comparisons
            if r["environment"] == "local" and r["operation"] == "new_conversation"
        ),
        None,
    )
    if local:
        overhead = local["after"]["p50_seconds"]
        report += f"\n## Conditional latency budget\n\nThe observed local new-conversation median backend overhead is {overhead:.3f}s with deterministic graph output. Subtracting that observation from the2–4s objective leaves approximately {2 - overhead:.2f}–{4 - overhead:.2f}s for frontend transport, model inference and tools in an otherwise equivalent environment. This arithmetic is not a deployed or tail-latency budget. The measured laptop-to-Supabase backend path alone exceeds the complete objective and leaves no positive inference budget. Colocated measurement is required before assigning a real service SLO.\n"
    (D / "phase4b-performance-results.md").write_text(report)
    write(
        "changed-source-inventory.json",
        dict(
            baseline=BASE,
            files=[
                dict(
                    path=p,
                    sha256=hashlib.sha256((ROOT / p).read_bytes()).hexdigest(),
                    bytes=(ROOT / p).stat().st_size,
                )
                for p in paths
            ],
        ),
    )
    print(
        "Evidence summaries generated:",
        len(inventory),
        "benchmark runs",
        len(requests),
        "samples",
    )


if __name__ == "__main__":
    main()
