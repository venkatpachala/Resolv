"""Guarded Phase4B failure injection against an existing restricted-role database.

No migrations, grants or DDL. Local PostgreSQL only for the larger race matrix;
staging is explicitly pinned and limited to a conservative synthetic subset.
"""

from __future__ import annotations
import argparse, importlib.util, json, os, time, uuid
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["local", "staging"], required=True)
    parser.add_argument("--project-ref")
    parser.add_argument("--authorize-synthetic-writes", action="store_true")
    parser.add_argument("--label", required=True)
    parser.add_argument("--cleanup-only", action="store_true")
    args = parser.parse_args()
    if not args.authorize_synthetic_writes:
        parser.error("Explicit synthetic write authorization required")
    if not __import__("re").fullmatch("[a-zA-Z0-9_-]{1,60}", args.label):
        parser.error("Invalid label")
    from evaluation.supabase_stage import PROJECT, environment

    if args.target == "staging" and args.project_ref != PROJECT:
        parser.error("Pinned staging required")
    out = Path("docs/backend-release/evidence/phase4b") / args.label
    out.mkdir(parents=True, exist_ok=False)
    if args.target == "staging":
        values = environment("resolv_app")
    else:
        values = dict(
            APP_ENV="production",
            DATABASE_URL="postgresql+psycopg2://d2c_test_app:integration-test-only@127.0.0.1:55432/d2c_test",
            DB_POOL_SIZE="2",
            DB_MAX_OVERFLOW="0",
            DB_POOL_TIMEOUT_SECONDS="10",
            DB_STATEMENT_TIMEOUT_MS="20000",
            TOOLS_MODE="mock",
            LIVE_REFUNDS_ENABLED="0",
            KNOWLEDGE_EMBEDDINGS="none",
            PINECONE_API_KEY="",
            OPENAI_API_KEY="unconfigured",
            LLM_PROVIDER="openai",
            SUPERVISOR_MODEL="gpt-4o-mini",
            PLANNER_MODEL="gpt-4o-mini",
            QA_MODEL="gpt-4o-mini",
            OPS_SESSION_SECRET="synthetic-phase4b-only-not-a-deployment-secret",
            PUBLIC_APP_URL="https://resolv-staging.invalid",
            SHOPIFY_API_VERSION="2026-07",
        )
    from cryptography.fernet import Fernet

    values.setdefault("CREDENTIAL_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    effective = values["DATABASE_URL"]
    os.environ.update(values)
    os.environ.pop("MIGRATION_DATABASE_URL", None)
    if args.target == "local":
        os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    from db.session import SessionLocal, engine, build_database_engine, ensure_schema
    import db.session as database

    if args.target == "local":
        with patch.dict(os.environ, {"APP_ENV": "development"}):
            engine = build_database_engine(effective)
        SessionLocal.configure(bind=engine)
        database.engine = engine
        os.environ["DATABASE_URL"] = effective
    ensure_schema()
    from db.migrate import verify_schema
    from sqlalchemy import select, text
    from db import models as m
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from controlplane.keys import ensure_tenant
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope
    import pytest

    suite = load(
        "tests/platform/test_phase4b_execution.py", "phase4b_execution_scenarios"
    )
    graph = load("tests/platform/test_phase4b_graph.py", "phase4b_graph_scenarios")
    workers = load(
        "tests/workflows/test_phase4b_fencing.py", "phase4b_worker_scenarios"
    )
    fixtures = load("tests/workflows/conftest.py", "phase4b_workflow_fixtures")
    graph.init_db = lambda: (
        verify_schema()
    )  # fixture-only schema bootstrap is forbidden on restricted roles

    def journey():
        tenant = "p4b_db_" + uuid.uuid4().hex[:14]
        with use_tenant(tenant), provenance_scope("TEST"):
            ensure_tenant(tenant)
            auth = create_customer_session(tenant, "synthetic_" + uuid.uuid4().hex)
            mem = MemoryService()
            session = mem.create_session(auth.customer_ref, tenant)
            case = mem.create_case(session.session_id, auth.customer_ref, tenant)
            session.active_case_id = case.case_id
        return tenant, auth, mem, session, case

    with engine.connect() as c:
        role = c.scalar(text("SELECT current_user"))
        assert role == ("resolv_app" if args.target == "staging" else "d2c_test_app")
        assert not any(
            c.execute(
                text(
                    "SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
                )
            ).one()
        )
    report = {
        "target": args.target,
        "role": role,
        "status": "RUNNING",
        "synthetic": True,
        "checks": {},
        "no_remote_DDL": True,
        "pool_size": 2,
        "max_overflow": 0,
    }

    def save():
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    from observability.runtime_profile import instrument, measure
    from runtime.turn import TurnExecution
    from runtime.admission import AdmissionController

    from workflows.lease import ExecutionLease

    measured = [
        (ExecutionLease, "__exit__", "lease.release"),
        (TurnExecution, "close", "turn.cleanup"),
        (TurnExecution, "hydrate", "turn.context_hydration"),
        (TurnExecution, "begin_finalization", "turn.begin_finalization"),
        (TurnExecution, "finish", "turn.persistence"),
        (AdmissionController, "acquire", "turn.queue_wait"),
    ]

    def check(name, fn):
        started = time.monotonic()
        stats = {}
        try:
            with instrument(engine, measured), measure() as stats:
                fn()
            report["checks"][name] = {
                "status": "PASS",
                "seconds": time.monotonic() - started,
                "profile": stats,
                "profile_scope": "Includes synthetic fixture setup and assertion reads; cleanup stage is separately measured. Not pooled with API-only benchmarks.",
            }
        except BaseException as exc:
            report["checks"][name] = {
                "status": "FAIL",
                "seconds": time.monotonic() - started,
                "exception": type(exc).__name__,
            }
            import traceback

            report["failure_locations"] = [
                {"file": Path(f.filename).name, "line": f.lineno, "function": f.name}
                for f in traceback.extract_tb(exc.__traceback__)
            ]
            report["status"] = "FAIL"
            save()
            raise
        save()
        print(name, "PASS", flush=True)

    def run_journey(fn, *args):
        value = journey()
        with use_tenant(value[0]), provenance_scope("TEST"):
            return fn(value, *args)

    def forbidden(*a, **kw):
        raise RuntimeError("External provider/model/email execution prohibited")

    with ExitStack() as stack:
        for name in [
            "requests.sessions.Session.request",
            "smtplib.SMTP",
            "langchain_openai.ChatOpenAI.invoke",
            "langchain_ollama.ChatOllama.invoke",
        ]:
            stack.enter_context(patch(name, forbidden))
        if args.cleanup_only:
            for name in [
                "test_cancelled_turn_releases_both_owned_leases",
                "test_task_cancel_drains_blocking_provider",
                "test_repeated_task_cancellation_still_drains_worker",
            ]:
                check(name, lambda name=name: run_journey(getattr(suite, name)))
            report["status"] = "PASS"
            save()
            engine.dispose()
            print("Cancellation cleanup PASS", flush=True)
            return
        # Same assertions as pytest, real PostgreSQL storage/locks. Test fixture
        # creation is outside the measured execution and does not run migrations.
        for name in [
            "test_replay_and_changed_input_conflict",
            "test_concurrent_duplicate_turn",
            "test_interrupted_finalization_rolls_back_and_can_retry",
            "test_expired_lease_successor_wins_and_old_runner_is_fenced",
            "test_two_capabilities_cannot_execute_same_case_concurrently",
        ]:
            if args.target == "staging" and name not in {
                "test_replay_and_changed_input_conflict",
                "test_interrupted_finalization_rolls_back_and_can_retry",
            }:
                continue
            check(name, lambda name=name: run_journey(getattr(suite, name)))
        causes = (
            [
                "takeover",
                "lease_loss",
                "expiry",
                "revoke",
                "pause",
                "verification",
                "case_revision",
                "cancel",
                "disconnect",
            ]
            if args.target == "local"
            else ["takeover", "pause"]
        )
        for cause in causes:
            check(
                "late_result_" + cause,
                lambda cause=cause: run_journey(
                    suite.test_late_response_cannot_commit_after_authority_changes,
                    cause,
                ),
            )
        if args.target == "local":
            for change in [
                "owner_revoke",
                "owner_password",
                "owner_disable",
                "api_revoke",
                "api_role",
            ]:
                check(
                    "actor_" + change,
                    lambda change=change: run_journey(
                        suite.test_actor_authority_is_fresh_at_commit, change
                    ),
                )

            # PostgreSQL proves the locked finalization serializes a takeover.
            def atomic_boundary():
                import asyncio
                from concurrent.futures import ThreadPoolExecutor
                from runtime.chat_service import ChatService
                from runtime.turn import current_turn, persistence_session

                value = journey()
                tenant, auth, mem, session, case = value
                started = __import__("threading").Event()
                with ThreadPoolExecutor(max_workers=1) as pool:

                    async def handler(cmd):
                        turn = current_turn()
                        turn.hydrate(session, case, {}, [])
                        turn.begin_finalization()

                        def takeover():
                            with use_tenant(tenant), SessionLocal() as db:
                                started.set()
                                row = db.get(
                                    m.CaseRow, case.case_id, with_for_update=True
                                )
                                db.add(
                                    m.OperatorCaseRow(
                                        id=case.case_id,
                                        tenant_id=tenant,
                                        human_owned=True,
                                    )
                                )
                                row.updated_at = __import__(
                                    "datetime"
                                ).datetime.utcnow()
                                db.commit()

                        future = pool.submit(takeover)
                        assert started.wait(2)
                        await __import__("asyncio").sleep(0.05)
                        assert not future.done()
                        mem.append_message(
                            session, "assistant", "accepted before takeover"
                        )
                        return {"response": "accepted before takeover"}

                    with use_tenant(tenant), provenance_scope("TEST"):
                        result = asyncio.run(
                            ChatService(handler).handle(suite.command(value))
                        )
                        assert isinstance(result, dict)
                assert suite.counts(value) == (1, 1)
                with use_tenant(tenant), SessionLocal() as db:
                    assert db.get(m.OperatorCaseRow, case.case_id).human_owned

            check("atomic_finalization_before_takeover", atomic_boundary)

            def deadline_reset():
                from runtime.turn import TurnContext, TurnExecution
                from workflows.lease import ExecutionLease
                from sqlalchemy.exc import DBAPIError

                value = journey()
                tenant, auth, mem, session, case = value
                with (
                    use_tenant(tenant),
                    ExecutionLease("chat:" + auth.id, SessionLocal) as lease,
                ):
                    turn = TurnExecution(
                        TurnContext(
                            uuid.uuid4().hex,
                            "synthetic",
                            tenant,
                            auth.customer_ref,
                            auth.id,
                            "TEST",
                            time.monotonic() + 0.12,
                            lease.key,
                            lease.owner,
                        )
                    )
                    with turn.activate():
                        try:
                            with SessionLocal() as db:
                                db.execute(text("SELECT pg_sleep(0.5)"))
                        except DBAPIError as exc:
                            assert exc.orig.pgcode == "57014"
                        else:
                            raise AssertionError(
                                "Database deadline did not cancel query"
                            )
                with engine.connect() as c:
                    assert c.scalar(text("SHOW statement_timeout")) == "20s"
                    assert c.scalar(
                        text("SELECT current_setting('app.tenant_id',true)")
                    ) in (None, "")
                    assert c.scalar(
                        text("SELECT current_setting('app.customer_session_id',true)")
                    ) in (None, "")
                    assert c.scalar(text("SELECT 1")) == 1

            check("deadline_statement_cancel_and_pool_reset", deadline_reset)
            check(
                "cancelled_case_and_capability_leases_cleaned",
                lambda: run_journey(
                    suite.test_cancelled_turn_releases_both_owned_leases
                ),
            )

        if args.target == "local":

            def compiled(name, *params):
                mp = pytest.MonkeyPatch()
                try:
                    # The role cannot bootstrap schema. Verify the already
                    # qualified schema in place of test-fixture initialization.
                    mp.setattr("db.session.init_db", lambda: verify_schema(engine))
                    calls = graph.graph_models.__wrapped__(mp)
                    return getattr(graph, name)(calls, *params)
                finally:
                    mp.undo()

            for text_value in [
                "What is the return policy?",
                "What is the refund policy?",
                "What is the refund policy for INR 500 purchases?",
                "Explain returns.",
            ]:
                check(
                    "compiled_policy_" + str(len(report["checks"])),
                    lambda text_value=text_value: compiled(
                        "test_actual_graph_informational_zero_limit", text_value
                    ),
                )
            for name in [
                "test_actual_graph_anonymous_financial_action",
                "test_actual_graph_pending_approval",
                "test_actual_graph_unknown_and_policy_action_switch",
                "test_actual_graph_test_provenance",
                "test_actual_graph_mixed_action_requires_identity",
                "test_actual_graph_verified_refund_with_zero_allowance_is_held",
                "test_human_owned_http_does_not_enter_compiled_graph",
            ]:
                check(name, lambda name=name: compiled(name))

            def worker_case(change):
                value = journey()
                tenant, auth, mem, session, case = value
                with use_tenant(tenant), provenance_scope("TEST"):
                    with SessionLocal() as db:
                        db.add(
                            m.PlatformTenantRow(
                                tenant_id=tenant,
                                config_json={"automations": {"refund": True}},
                            )
                        )
                        db.commit()
                    from workflows.engine import WorkflowEngine

                    tools = fixtures.FakeTools()
                    world = {
                        "tenant_id": tenant,
                        "customer_id": auth.customer_ref,
                        "session": session,
                        "case": case,
                        "tools": tools,
                        "engine": WorkflowEngine(
                            tool_registry=tools, sleeper=lambda _: None
                        ),
                        "memory": mem,
                    }
                    ctx = lambda **slots: fixtures.make_ctx(world, **slots)
                    if change == "restart":
                        mp = pytest.MonkeyPatch()
                        try:
                            workers.test_worker_interruption_before_step_save_can_resume(
                                world, ctx, mp
                            )
                        finally:
                            mp.undo()
                    else:
                        workers.test_worker_late_provider_response_cannot_save_stale_step(
                            world, ctx, change
                        )

            for change in [
                "takeover",
                "lease_loss",
                "cancelled",
                "verification",
                "case_revision",
                "pause",
                "restart",
            ]:
                check("worker_" + change, lambda change=change: worker_case(change))
        report["status"] = "PASS"
        save()
    engine.dispose()
    print("Phase4B", args.target, "PASS", len(report["checks"]), flush=True)


if __name__ == "__main__":
    main()
