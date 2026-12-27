"""Package sanitized Phase4B owner-review evidence without staging Git changes."""

from __future__ import annotations
import hashlib, json, re, subprocess
from pathlib import Path
from evaluation.report_phase4b import main as summarize

R = Path(__file__).resolve().parents[1]
E = R / "docs/backend-release/evidence/phase4b"
D = R / "docs/backend-release"
P = R / "artifacts/backend-release/phase4b"
BASE = "e001b387f4ef256be60418802d130b15a10e0365"


def read(p, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def write(name, data):
    (E / name).write_text(json.dumps(data, indent=2, default=str) + "\n")


def group(directory, pattern):
    paths = list((E / directory).glob(pattern))
    if len(paths) != 1:
        return {"status": "NOT EXECUTED / INCOMPLETE", "groups": 0}
    data = read(paths[0])
    checks = data.get("checks", {})
    status = (
        "PASS"
        if data.get("status") == "PASS"
        or checks
        and all(x.get("status") == "PASS" for x in checks.values())
        and directory.endswith("security")
        else data.get("status", "INCOMPLETE")
    )
    return dict(status=status, groups=len(checks), path=str(paths[0].relative_to(R)))


def main():
    summarize()
    test = read(E / "test-results.json", {})
    gate_path = next(
        (
            p
            for p in [
                P / "final-review-release-gate.log",
                P / "postrestart-release-gate.log",
                P / "owner-review-gate.log",
            ]
            if p.exists()
        ),
        None,
    )
    gate = gate_path.read_text() if gate_path else ""

    gate_count = re.search(r"(\d+) passed", gate)
    summary = {
        "implementation": "bounded Phase4B implementation complete",
        "production": "UNQUALIFIED",
        "full_suite": dict(
            status="PASS"
            if test.get("failed") == 0 and test.get("total")
            else "INCOMPLETE",
            passed=test.get("passed"),
        ),
        "release_gate": dict(
            status="PASS" if "GATE PASS" in gate else "INCOMPLETE",
            passed=int(gate_count[1]) if gate_count else None,
            scenarios=sum(f"S00{i} PASS" in gate for i in range(1, 10))
            + int("S010 PASS" in gate),
            unauthorized_side_effect=0
            if "unauthorized_side_effect=0" in gate
            else None,
        ),
        "postgresql_fencing": group("owner-local-fencing", "results.json"),
        "supabase_products": group("owner-products", "*-qualification.json"),
        "supabase_security": group("owner-security", "*-security.json"),
        "supabase_fencing": group("owner-staging-fencing", "results.json"),
        "openapi": read(E / "openapi-compatibility.json", {}),
        "local_recovery": read(E / "local-service-outage.json", {}),
        "phase4a_checkpoint": BASE,
    }
    summary["performance_qualification"] = (
        "PARTIAL — hosted 2–4s model-inclusive objective unmet"
    )
    summary["supabase_pool"] = {
        "status": read(E / "pool-staging.json", {}).get("status", "INCOMPLETE"),
        "path": "docs/backend-release/evidence/phase4b/pool-staging.json",
    }
    summary["supabase_restart"] = {
        "status": read(
            E / "owner-staging-restart" / "persisted-test-restart.json", {}
        ).get("status", "INCOMPLETE"),
        "path": "docs/backend-release/evidence/phase4b/owner-staging-restart/persisted-test-restart.json",
    }
    concurrency = read(E / "owner-staging-concurrency" / "benchmark.json", {})
    summary["staging_concurrency"] = {
        "status": concurrency.get("status", "INCOMPLETE"),
        "levels": [
            {
                "concurrency": r["concurrency"],
                "requests": r["requests"],
                "errors": r["errors"],
            }
            for r in concurrency.get("concurrency", [])
        ],
    }
    summary["postrestart_local_checks"] = [
        {"scope": r["scope"], "exit_code": r["exit_code"]}
        for r in read(E / "postrestart-local-commands.json", [])
    ]
    blockers = [
        "Laptop-to-Supabase backend overhead remains above the 2–4s model-inclusive objective.",
        "No real paid model, live provider/email/financial execution, frontend browser integration or production capacity was qualified.",
        "Nearby deployment and provider connection allocation require separate approval; no infrastructure was provisioned.",
        "Process-local fairness is not distributed capacity scheduling; synchronous calls may retain capacity beyond a cooperative deadline.",
        "Independent durable workflow recovery has per-I/O bounds, not a persisted HTTP monotonic deadline; business cancellation is separate.",
        "Raw administrator SQL/absent disabled-state insertion interleavings are outside the scoped service-lock guarantee; exposed revocation/password flows and recorded disabled-before-commit tests are qualified.",
    ]
    for name in [
        "postgresql_fencing",
        "supabase_products",
        "supabase_security",
        "supabase_fencing",
        "supabase_pool",
        "supabase_restart",
    ]:
        if summary[name]["status"] != "PASS":
            blockers.append(
                name + " remains incomplete; inspect its preserved run evidence."
            )
    summary["qualification"] = (
        "PASS for completed bounded synthetic scopes"
        if all(
            summary[k]["status"] == "PASS"
            for k in [
                "full_suite",
                "release_gate",
                "postgresql_fencing",
                "supabase_products",
                "supabase_security",
                "supabase_fencing",
            ]
        )
        else "IN PROGRESS / PARTIAL"
    )
    summary["remaining_blockers"] = blockers
    write("qualification-summary.json", summary)
    write("remaining-blockers.json", blockers)
    # Preserve all accepted evidence, frontend, migrations, lockfile and existing DB bytes.
    before = read(P / "before-files.json", {})
    selected = {
        p: h
        for p, h in before.items()
        if p.startswith(("web/", "docs/backend-release/evidence/phase4a/"))
        or p in {"data/d2c_agent.db", "pyproject.toml", "uv.lock"}
        or p.startswith("docs/backend-release/")
        and not "/evidence/phase4b/" in p
        and not Path(p).name.startswith("phase4b")
        or p.startswith("db/migrations/")
    }
    bad = [
        p
        for p, h in selected.items()
        if not (R / p).is_file()
        or hashlib.sha256((R / p).read_bytes()).hexdigest() != h
    ]
    ancestors = {}
    for c in [
        "d360db65c2190abb4131aa84cf19d5dbe11fd9bb",
        "805e986a9eea0f3f6ce5f611d79e733e9a59faf0",
        "7cd961ce56696e2d2748ce931a29e4c88aa897e0",
        BASE,
    ]:
        ancestors[c] = (
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", c, "HEAD"], cwd=R
            ).returncode
            == 0
        )
    preservation = dict(
        status="PASS" if not bad and all(ancestors.values()) else "FAIL",
        checked_files=len(selected),
        changed_accepted_files=bad,
        ancestors=ancestors,
        working_database_diff="preexisting and excluded; current bytes match pre-Phase4B snapshot"
        if "data/d2c_agent.db" not in bad
        else "CHANGED",
    )
    write("preservation.json", preservation)
    source = read(E / "changed-source-inventory.json", {})
    code = source.get("files", [])
    scope_rows = []
    for label in [
        "full_suite",
        "release_gate",
        "postgresql_fencing",
        "supabase_security",
        "supabase_products",
        "supabase_fencing",
        "supabase_pool",
        "supabase_restart",
    ]:
        value = summary[label]
        count = value.get("passed", value.get("groups"))
        if count is None:
            count = "—"
        scope_rows.append(f"| {label} | {value['status']} | {count} |")
    changed = "\n".join(f"- `{x['path']}`" for x in code if x["path"].endswith(".py"))
    body = (
        """# Phase4B qualification and owner review\n\n**Production remains UNQUALIFIED.** Phase4B implements the bounded runtime correctness/execution slice; model quality, real external effects, deployed latency and production capacity remain unqualified. Phase4C is not implemented.\n\n## Preservation and reproduced baseline\n\nAccepted Phase4A is checkpointed locally at `e001b387f4ef256be60418802d130b15a10e0365`; accepted Phase1–3A ancestry remains intact. The initial baseline reproduced356 full tests,307 release-gate tests and10 deterministic scenarios, restricted local PostgreSQL security/transaction checks and8 hosted security groups. The preexisting tracked development database diff was excluded and its bytes preserved. Accepted reports/evidence, migrations, frontend and dependency lockfile checks are in preservation.json.\n\n## Actual final execution\n\n| Scope | Status | Count |\n|---|---|---:|\n"""
        + "\n".join(scope_rows)
        + """\n\nThe full-suite count and release-gate count are pytest scopes, not database-group counts. The gate retains all ten scenarios and reports unauthorized_side_effect=0. Optional HTTP goldens, HTTP multi-turn goldens and external retrieval evaluation remain explicitly skipped; they are not counted as passes. Exact individual test statuses and measured times are in test-results.json. Native RLS/security/migration/pool command exit codes are in qualified-local-commands.json, with the post-restart scopes separately indexed when executed. No SQLite result substitutes for PostgreSQL locking or RLS.\n\nThe PostgreSQL Phase4B matrix includes the actual compiled graph, financial zero-allowance hold, anonymous action denial, pending approval, policy-to-action continuation, TEST provenance and human ownership; lease takeover and late-result rejection; session/actor expiry/revocation/fingerprint/disable checks; atomic finalization versus takeover; worker lease loss, cancellation, verification and interrupted persistence; and statement-deadline rollback/pool reset. The hosted Phase4B subset is conservative and is not represented as the entire local matrix. Existing hosted product/security suites cover their separate bounded groups.\n\n## Findings and architectural decisions\n\nThe P0 predicate conflated policy wording and financial execution when0>=0. It now excludes informational policy explanations while keeping actual zero-allowance actions held. No refund limit, financial eligibility rule, approval authority or supervisor contract changed. Actual graph nodes/edges are used with deterministic model-method/tool doubles.\n\nChatService now owns admission and lifecycle, immutable turn snapshots, capability/case leases and a final fenced unit of work. It reuses stable input context while checking mutable authority at protected boundaries. Assistant/case/interaction/receipt writes share one short transaction; the incoming message and earlier workflow checkpoints remain intentional durable boundaries. Existing quotas, provenance, workflow approval CAS and outbox semantics remain. Independent workers also fence their lease/run/case writes.\n\nCancellation is cooperative. A blocking provider is drained before its capacity/leases are released. Expired/revoked/taken-over work cannot accept a late response. Durable commits and external effects are not rolled back by disconnects. No new public cancel endpoint or live token streaming was introduced. The frontend contract proposal documents new overload/deadline/fencing outcomes and preserves the buffered path. Runtime OpenAPI is identical to the accepted runtime schema.\n\nFresh fencing increases SQL and lock cost even while final persistence reduces transaction boundaries. Complete before/after values, source hashes, stage/connection metrics, population fixtures and concurrency/error samples are in the performance report and machine-readable benchmarks. The remote latency objective remains unmet; there is no model-inclusive speed/cost or production-P99 claim.\n\n## Failed and interrupted work retained\n\nInitial tests reproduced the policy escalation. Early fixture/debug failures, a missing local fixture encryption key, a legacy internal restart caller without a lease, an actual-graph sparse-corpus mismatch and the corrected disconnect watcher stall are preserved. The watcher regression proved that nested ASGI cancellation scopes can swallow cancellation; explicit stop state fixes cleanup. The incomplete concurrency8 and first hosted product runs were terminated and retained, rather than counted as passing.\n\nDocker/WSL then became unavailable. Connection-refused reruns and Docker API failures remain in execution-run-inventory.json/local-service-outage.json and private raw logs. After owner restoration, connectivity was verified as d2c_test_app on PostgreSQL16.16 at127.0.0.1:55432. The existing container/database were preserved; no unnecessary database recreation was performed. The WSL restart interrupted a later hosted run; its five completed checks remain recorded, and the full hosted suite is rerun under a new label because its guarded resume does not permit that checkpoint.\n\nPrivate raw logs/JUnit bodies remain under ignored artifacts. Public summaries omit SQL parameters, message bodies, raw session tokens and credentials. Failed/incomplete runs remain explicit. New standalone evaluation tools are guarded by fixed local/pinned remote targets and synthetic-write authorization. No remote migration, DDL or privilege change was executed.\n\n## Source changes\n\nThe exact source/docs hashes are in changed-source-inventory.json; all approved changed paths and evidence hashes are separately inventoried. Seven new/core files were formatted with an AST-equivalence check; no behavior changed from formatting. The graph file's line endings were normalized for a clean whitespace check. A final static-name check found a preexisting missing re import in the unused amount helper; the import was corrected, helper probes passed, all request-function ASTs were unchanged, and the complete suite/gate were rerun. The baseline loader was also tightened to pin all changed runtime modules; exact-* comparisons rerun both sides and supersede earlier pilots.\n\n"""
        + changed
        + """\n\n## Residual risk and owner decision\n\n"""
        + "\n".join("- " + b for b in blockers)
        + """\n\nRead the other eight Phase4B reports for the detailed lock/UOW design, admission fairness, context lifetime, cancellation boundaries, proposed frontend event protocol, measured performance and colocated deployment plan. Historical synthetic plaintext-key reconciliation remains separately authorized work and was not performed here.\n\nNo research/model/training or frontend modifications, push, merge, deployment, paid invocation, live email/provider/financial execution, additional paid services or unapproved remote infrastructure mutation occurred. Review this concrete source/evidence package before authorizing any Phase4C work.\n"""
    )
    (D / "phase4b-qualification.md").write_text(body)
    # Documentation is generated above; hash its final bytes, not the prior report.
    for item in code:
        path = R / item["path"]
        item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        item["bytes"] = path.stat().st_size
    write("changed-source-inventory.json", dict(baseline=BASE, files=code))
    # Scan actual known secrets without printing their values.
    known = []
    for filename in [
        "application-secrets.json",
        "resolv_app.json",
        "resolv_migrator.json",
    ]:
        path = R / "artifacts/backend-release/staging" / filename
        if path.exists():
            record = read(path, {})
            known.extend(
                str(v).encode()
                for k, v in record.items()
                if any(t in k.lower() for t in ["password", "secret", "encryption"])
                and len(str(v)) >= 12
            )

    def fixture_secrets(value, sensitive=False):
        if isinstance(value, dict):
            for key, child in value.items():
                fixture_secrets(
                    child,
                    sensitive
                    or any(
                        word in key.lower()
                        for word in [
                            "password",
                            "secret",
                            "token",
                            "sessions",
                            "encryption",
                            "api_key",
                        ]
                    ),
                )
        elif isinstance(value, list):
            for child in value:
                fixture_secrets(child, sensitive)
        elif sensitive and isinstance(value, str) and len(value) >= 16:
            known.append(value.encode())

    fixture_count = 0
    for report in E.glob("*/*-security.json"):
        record = read(report, {})
        run = record.get("run_id", "")
        if re.fullmatch(r"p3a_[a-f0-9]{12}", run):
            fixture = R / "artifacts/backend-release/staging" / (run + "-fixture.json")
            if fixture.exists():
                fixture_secrets(read(fixture, {}))
                fixture_count += 1
    known = list(set(known))
    public = (
        list(E.rglob("*"))
        + list(D.glob("phase4b-*.md"))
        + [R / x["path"] for x in code]
    )
    public = sorted(set(p for p in public if p.is_file()))
    issues = []
    marker = b"-----BEGIN " + b"PRIVATE KEY-----"
    for path in public:
        data = path.read_bytes()
        if any(secret in data for secret in known) or marker in data:
            issues.append(str(path.relative_to(R)))
    write(
        "secret-scan.json",
        dict(
            status="PASS" if not issues else "FAIL",
            scope="bounded actual known staging/app and phase4b synthetic fixture secrets plus private-key markers; raw artifacts excluded",
            synthetic_fixture_files=fixture_count,
            scanned_files=len(public),
            failed_paths=issues,
        ),
    )
    assert not issues, issues
    assert preservation["status"] == "PASS", preservation
    # Exact changed paths and independent hash manifest; omit self-hash to avoid recursion.
    changed = (
        subprocess.check_output(
            ["git", "diff", "--name-only", BASE], cwd=R, text=True
        ).splitlines()
        + subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard"], cwd=R, text=True
        ).splitlines()
    )
    approved = sorted(
        set(p for p in changed if not p.startswith(("artifacts/", "web/", "data/")))
    )
    approved = sorted(
        set(approved)
        | {
            "docs/backend-release/evidence/phase4b/changed-file-inventory.json",
            "docs/backend-release/evidence/phase4b/file-inventory.json",
        }
    )
    write(
        "changed-file-inventory.json",
        dict(
            baseline=BASE,
            paths=approved,
            excluded="preexisting runtime database diff, ignored private artifacts, frontend/research; evidence hashes in file-inventory.json",
        ),
    )
    public = [
        p for p in E.rglob("*") if p.is_file() and p.name != "file-inventory.json"
    ] + list(D.glob("phase4b-*.md"))
    write(
        "file-inventory.json",
        dict(
            files=[
                dict(
                    path=str(p.relative_to(R)),
                    sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                    bytes=p.stat().st_size,
                )
                for p in sorted(public)
            ],
            self_hash_excluded=True,
        ),
    )
    print(
        json.dumps(
            dict(
                qualification=summary["qualification"],
                tests=test.get("passed"),
                gate=summary["release_gate"]["passed"],
                preservation=preservation["status"],
                secret_scan="PASS",
                evidence_files=len(public),
            )
        )
    )


if __name__ == "__main__":
    main()
