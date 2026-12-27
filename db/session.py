import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase


DEFAULT_SQLITE_URL = "sqlite:///./data/d2c_agent.db"


def get_database_url() -> str:
    url = os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


class Base(DeclarativeBase):
    pass


def build_database_engine(url=None):
    url = url or get_database_url()
    if url.startswith("postgres://") or url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url.split("://", 1)[1]

    # Ensure SQLite folder exists
    if url.startswith("sqlite:///./"):
        db_path = url.replace("sqlite:///./", "")
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    connect_args = {}
    if url.startswith("sqlite:"):
        connect_args = {"check_same_thread": False}

    options = {}
    if url.startswith("postgresql"):
        if os.getenv("DB_CONNECTION_MODE", "direct") not in {"direct", "session"}:
            raise ValueError("Only direct PostgreSQL or qualified session pooling is supported")
        from sqlalchemy.engine import make_url
        parsed = make_url(url)
        if (os.getenv("DB_SSLMODE") or parsed.query.get("sslmode")) != "verify-full" and os.getenv("APP_ENV") == "production":
            raise ValueError("Production PostgreSQL requires verify-full TLS")
        connect_args = {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT_SECONDS", "10"))}
        if os.getenv("DB_SSLMODE"):
            connect_args["sslmode"] = os.environ["DB_SSLMODE"]
        if os.getenv("DB_SSLROOTCERT"):
            connect_args["sslrootcert"] = os.environ["DB_SSLROOTCERT"]
        if connect_args["connect_timeout"] <= 0 or int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "20000")) <= 0:
            raise ValueError("Database connection and statement deadlines must be positive")
        options = {"pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
                   "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "5")),
                   "pool_timeout": float(os.getenv("DB_POOL_TIMEOUT_SECONDS", "10"))}
        if options["pool_size"] < 1 or options["max_overflow"] < 0 or options["pool_timeout"] <= 0:
            raise ValueError("Database pool limits must be bounded and positive")
    database_engine = create_engine(
        url,
        future=True,
        echo=False,
        connect_args=connect_args,
        pool_pre_ping=True,
        **options,
    )
    if url.startswith("postgresql"):
        from sqlalchemy import event
        statement_timeout = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "20000"))

        @event.listens_for(database_engine, "connect")
        def configure_statement_timeout(connection, record):
            # Session poolers can ignore startup options. Set the timeout on the
            # established backend session and commit it before application work.
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('statement_timeout', %s, false)",
                               (str(statement_timeout),))
            connection.commit()
    return database_engine


engine = build_database_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def _bind_tenant_guc(session, transaction, connection) -> None:
    """Postgres RLS reads app.tenant_id. An empty value matches no rows."""
    if connection.dialect.name != "postgresql":
        return
    from sqlalchemy import text

    from controlplane.tenant_context import current_scope
    from runtime.turn import current_turn
    import time
    turn = current_turn()
    if turn and not session.info.get('execution_lease_internal'):
        turn.checkpoint('database transaction')
        remaining_ms = max(1, int((turn.context.deadline - time.monotonic()) * 1000))
        connection.execute(text("SELECT set_config('app.tenant_id', :tenant_id, true), set_config('statement_timeout', :timeout, true)"),
            {'tenant_id': current_scope().tenant_id or '',
             'timeout': str(min(int(os.getenv('DB_STATEMENT_TIMEOUT_MS', '20000')), remaining_ms))})
        return

    connection.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": current_scope().tenant_id or ""},
    )


from sqlalchemy import event
from sqlalchemy.orm import Session as _OrmSession

event.listen(_OrmSession, "after_begin", _bind_tenant_guc)


def init_db() -> None:
    """Create tables if they do not exist, then apply the pilot SQL once."""
    from db import models  # noqa: F401
    from db.migrate import apply_migrations

    apply_migrations()
    print(f"[DB] Initialized {engine.dialect.name} database")


def ensure_schema() -> None:
    from controlplane.settings import production
    if not production():
        init_db()
        return
    from sqlalchemy import text
    from db.migrate import verify_schema
    verify_schema()
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Production requires PostgreSQL")
    with engine.connect() as connection:
        flags = connection.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
        owns = connection.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND pg_has_role(current_user, tableowner, 'USAGE')")).scalar_one()
        can_create = connection.execute(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE') OR has_database_privilege(current_user, current_database(), 'CREATE')")).scalar_one()
    if flags[0] or flags[1] or owns or can_create:
        raise RuntimeError("Application database role must not own schema objects, create schema objects or bypass RLS")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


from controlplane.provenance import assign_provenance
event.listen(_OrmSession, "before_flush", assign_provenance)


def _fence_chat_writes(session, flush_context, instances):
    # Imported lazily: no competing session factory, and no cross-request cache.
    from runtime.turn import current_turn
    turn = current_turn()
    from db.models import ExecutionLeaseRow
    mutations = list(session.new) + list(session.dirty) + list(session.deleted)
    if turn and any(not isinstance(row, ExecutionLeaseRow) for row in mutations):
        turn.checkpoint('database write')
        if session.info.get('turn_fenced') != turn.context.turn_id:
            turn.fence(session)
            session.info['turn_fenced'] = turn.context.turn_id
        from db.models import CaseRow
        session.info['turn_case_rows'] = [row for row in session.dirty
            if isinstance(row, CaseRow) and row.case_id == turn.context.case_id]


def _fence_workflow_writes(session, flush_context, instances):
    from workflows.lease import current_workflow_fence
    from db.models import ExecutionLeaseRow, CaseRow
    fence = current_workflow_fence()
    if fence and any(not isinstance(row, ExecutionLeaseRow) for row in list(session.new)+list(session.dirty)+list(session.deleted)):
        if session.info.get('workflow_fenced') != fence.lease.owner:
            fence.fence(session)
            session.info['workflow_fenced'] = fence.lease.owner
        session.info['workflow_case_rows'] = [row for row in session.dirty if isinstance(row,CaseRow) and row.case_id==fence.ctx.case_id]


def _clear_chat_fence(session, transaction):
    if transaction.parent is None:
        session.info.pop('turn_fenced', None)
        session.info.pop('workflow_fenced', None)
        session.info.pop('turn_case_committed_revision', None)
        session.info.pop('workflow_case_committed_revision', None)


def _check_chat_commit(session):
    # Owner-conditional lease cleanup must remain possible after cancellation.
    # Business writes still pass the flush/bulk fences in their own UOWs.
    if session.info.get('execution_lease_internal'):
        return
    from runtime.turn import checkpoint
    checkpoint('commit')


event.listen(_OrmSession, 'before_flush', _fence_chat_writes)
event.listen(_OrmSession, 'before_flush', _fence_workflow_writes)
event.listen(_OrmSession, 'before_commit', _check_chat_commit)
event.listen(_OrmSession, 'after_transaction_end', _clear_chat_fence)


def _fence_chat_bulk_writes(state):
    # Lease acquire/heartbeat/release have their own owner-conditional CAS and
    # must also work before a conversation execution context exists.
    if getattr(getattr(state.statement, 'table', None), 'name', None) == 'execution_leases':
        return
    if state.is_update or state.is_delete or state.is_insert:
        from runtime.turn import current_turn
        turn = current_turn()
        from workflows.lease import current_workflow_fence
        fence = current_workflow_fence()
        if turn:
            turn.checkpoint('database mutation')
            if state.session.info.get('turn_fenced') != turn.context.turn_id:
                turn.fence(state.session)
                state.session.info['turn_fenced'] = turn.context.turn_id
        if fence and state.session.info.get('workflow_fenced') != fence.lease.owner:
            fence.fence(state.session)
            state.session.info['workflow_fenced'] = fence.lease.owner


event.listen(_OrmSession, 'do_orm_execute', _fence_chat_bulk_writes)


def _remember_chat_case_write(session, flush_context):
    workflow_rows = session.info.pop('workflow_case_rows', [])
    if workflow_rows:
        row = workflow_rows[-1]
        session.info['workflow_case_committed_revision'] = (row.updated_at,row.status)
    rows = session.info.pop('turn_case_rows', [])
    if rows:
        row = rows[-1]
        session.info['turn_case_committed_revision'] = (row.updated_at, row.status)


def _accept_chat_case_revision(session):
    from runtime.turn import current_turn
    turn = current_turn()
    from workflows.lease import current_workflow_fence
    fence = current_workflow_fence()
    workflow_revision = session.info.pop('workflow_case_committed_revision', None)
    if fence and workflow_revision:
        fence.case_revision=workflow_revision[0]
        fence.own_resolved=workflow_revision[1]=='resolved'
    revision = session.info.pop('turn_case_committed_revision', None)
    if turn and revision and turn.db is not session and turn.case_revision is not None:
        # Advance only for our own committed workflow checkpoint, after its
        # authority check held the same CaseRow lock. External updates still fail.
        turn.case_revision = revision[0]
        turn.own_resolved = revision[1] == 'resolved'


event.listen(_OrmSession, 'after_flush_postexec', _remember_chat_case_write)
event.listen(_OrmSession, 'after_commit', _accept_chat_case_revision)
