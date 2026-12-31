"""006: additive, tenant-scoped derived artifacts. No source backfill or activation."""
import re

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, inspect, text

from db.knowledge_models import TABLES

RUNTIME_ROLES = ("d2c_test_app", "d2c_app", "resolv_app")
PREDICATE = "current_setting('app.tenant_id', true) <> '' AND tenant_id = current_setting('app.tenant_id', true)"


def require_pgvector(connection):
    if connection.dialect.name != "postgresql":
        return
    installed = connection.execute(text(
        "SELECT e.extversion, n.nspname FROM pg_extension e "
        "JOIN pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='vector'"
    )).first()
    if not installed or installed[1] != "public":
        raise RuntimeError("Migration 006 requires operator-installed pgvector in public; application roles never install extensions")
    version = tuple(int(part) for part in installed[0].split(".")[:3])
    if version < (0, 8, 1):
        raise RuntimeError("Migration 006 requires pgvector >= 0.8.1")


def _runtime_roles(connection):
    for role in RUNTIME_ROLES:
        flags = connection.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=:role"),
                                   {"role": role}).first()
        if flags:
            if any(flags):
                raise RuntimeError("Knowledge runtime roles must not bypass RLS")
            yield role


def _sqlite_integrity(connection, tables):
    """New-table FK safety even for historical SQLite connections with FK off.

    Native FK declarations are also present and tested with PRAGMA FK enabled.
    Do not change the legacy application's global SQLite FK behavior here.
    """
    for table in tables:
        for fk in sorted(table.foreign_key_constraints, key=lambda item: item.name):
            parent = next(iter(fk.elements)).column.table.name
            fields = [(element.parent.name, element.column.name) for element in fk.elements]
            match = " AND ".join(f'p."{remote}" = NEW."{local}"' for local, remote in fields)
            for operation in ("INSERT", "UPDATE"):
                connection.exec_driver_sql(
                    f'CREATE TRIGGER IF NOT EXISTS "{fk.name}_{operation.lower()}" BEFORE {operation} ON "{table.name}" '
                    f'WHEN NOT EXISTS (SELECT 1 FROM "{parent}" p WHERE {match}) '
                    "BEGIN SELECT RAISE(ABORT, 'invalid knowledge parent association'); END"
                )
            # RESTRICT parent deletion/key changes even when PRAGMA FK is off.
            match_old = " AND ".join(f'c."{local}" = OLD."{remote}"' for local, remote in fields)
            for operation in ("DELETE", "UPDATE"):
                changed = "" if operation == "DELETE" else "(" + " OR ".join(
                    f'NEW."{remote}" IS NOT OLD."{remote}"' for _, remote in fields) + ") AND "
                connection.exec_driver_sql(
                    f'CREATE TRIGGER IF NOT EXISTS "{fk.name}_parent_{operation.lower()}" BEFORE {operation} ON "{parent}" '
                    f'WHEN {changed}EXISTS (SELECT 1 FROM "{table.name}" c WHERE {match_old}) '
                    "BEGIN SELECT RAISE(ABORT, 'knowledge parent is referenced'); END"
                )
    for operation in ("INSERT", "UPDATE"):
        connection.exec_driver_sql(
            f"CREATE TRIGGER IF NOT EXISTS knowledge_vector_{operation.lower()} BEFORE {operation} ON knowledge_embeddings "
            "WHEN EXISTS (SELECT 1 FROM json_each(NEW.embedding) WHERE type NOT IN ('integer','real') "
            "OR abs(CAST(value AS REAL)) > 3.4028234663852886e38) "
            "OR NOT EXISTS (SELECT 1 FROM json_each(NEW.embedding) WHERE CAST(value AS REAL) <> 0) "
            "BEGIN SELECT RAISE(ABORT, 'invalid knowledge embedding values'); END"
        )


def migrate_knowledge_infrastructure(connection):
    from db.session import Base
    from db import models

    require_pgvector(connection)
    # The source id remains globally unique; the tenant-qualified candidate key
    # is required by actual composite foreign keys, not by an application filter.
    parent_index = next(index for index in models.KnowledgeVersionRow.__table__.indexes
                        if index.name == "uq_knowledge_versions_tenant_id")
    parent_index.create(connection, checkfirst=True)
    tables = [table for table in Base.metadata.sorted_tables if table.name in TABLES]
    for table in tables:
        table.create(connection, checkfirst=True)
    if connection.dialect.name == "sqlite":
        _sqlite_integrity(connection, tables)
        return
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Knowledge infrastructure supports PostgreSQL and the SQLite test adapter only")
    roles = tuple(_runtime_roles(connection))
    for name in TABLES:
        connection.exec_driver_sql(f"ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY")
        connection.exec_driver_sql(f"ALTER TABLE public.{name} FORCE ROW LEVEL SECURITY")
        connection.exec_driver_sql(f"CREATE POLICY d2c_tenant_{name} ON public.{name} "
                                  f"USING ({PREDICATE}) WITH CHECK ({PREDICATE})")
        connection.exec_driver_sql(f"REVOKE ALL ON public.{name} FROM PUBLIC")
        for role in roles:
            connection.exec_driver_sql(f"REVOKE ALL ON public.{name} FROM {role}")
            connection.exec_driver_sql(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{name} TO {role}")


def _normalized_policy(value):
    return re.sub(r"\s|[()]|::text", "", value or "").lower()


def verify_knowledge_infrastructure(connection):
    from db.session import Base

    require_pgvector(connection)
    inspector = inspect(connection)
    parent_keys = inspector.get_indexes("knowledge_versions")
    if not any(index["unique"] and index["column_names"] == ["tenant_id", "id"] for index in parent_keys):
        raise RuntimeError("Knowledge source tenant key missing")
    for name in TABLES:
        model = Base.metadata.tables[name]
        actual_columns = {item['name']: item for item in inspector.get_columns(name)}
        if any(column.name not in actual_columns or actual_columns[column.name]['nullable'] != column.nullable
               for column in model.columns):
            raise RuntimeError("Knowledge required column missing or nullable: " + name)
        fks = inspector.get_foreign_keys(name)
        uniques = {tuple(item["column_names"]) for item in inspector.get_unique_constraints(name)}
        checks = {item["name"] for item in inspector.get_check_constraints(name)}
        for constraint in model.constraints:
            if isinstance(constraint, ForeignKeyConstraint):
                fields = list(constraint.column_keys)
                elements = list(constraint.elements)
                if not any(fk["constrained_columns"] == fields
                           and fk["referred_table"] == elements[0].column.table.name
                           and fk["referred_columns"] == [element.column.name for element in elements]
                           and fk.get("options", {}).get("ondelete", "").upper() == "RESTRICT"
                           and fk.get("options", {}).get("onupdate", "").upper() == "RESTRICT"
                           for fk in fks):
                    raise RuntimeError("Knowledge foreign key missing or incompatible: " + constraint.name)
            elif isinstance(constraint, UniqueConstraint):
                if tuple(constraint.columns.keys()) not in uniques:
                    raise RuntimeError("Knowledge unique constraint missing: " + constraint.name)
            elif isinstance(constraint, CheckConstraint):
                if constraint.name == "ck_kem_vector_nonzero" and connection.dialect.name != "postgresql":
                    continue
                if constraint.name == "ck_kem_json_array" and connection.dialect.name != "sqlite":
                    continue
                if constraint.name not in checks:
                    raise RuntimeError("Knowledge check constraint missing: " + constraint.name)
    chunk_columns = {item["name"]: item for item in inspector.get_columns("knowledge_chunks")}
    computed = chunk_columns["search_vector"].get("computed", {})
    if not computed.get("persisted") or "text_content" not in computed.get("sqltext", ""):
        raise RuntimeError("Knowledge stored search representation missing")
    if connection.dialect.name == "sqlite":
        triggers = {row[0] for row in connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='trigger'")}
        for name in ("knowledge_vector_insert", "knowledge_vector_update"):
            if name not in triggers:
                raise RuntimeError("Knowledge SQLite vector guard missing")
        for table in (Base.metadata.tables[name] for name in TABLES):
            for fk in table.foreign_key_constraints:
                if any(fk.name + suffix not in triggers for suffix in ("_insert", "_update", "_parent_delete", "_parent_update")):
                    raise RuntimeError("Knowledge SQLite association guard missing: " + fk.name)
        return
    vector_column = next(item for item in inspector.get_columns("knowledge_embeddings") if item["name"] == "embedding")
    if str(vector_column["type"]).upper() != "VECTOR" or getattr(vector_column["type"], "dim", None) is not None:
        raise RuntimeError("Knowledge pgvector column is incompatible")
    if str(chunk_columns["search_vector"]["type"]).upper() != "TSVECTOR" or "to_tsvector" not in computed["sqltext"]:
        raise RuntimeError("Knowledge PostgreSQL text-search column is incompatible")
    roles = tuple(_runtime_roles(connection))
    for name in TABLES:
        flags = connection.execute(text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid=to_regclass(:name)"), {"name": "public." + name}).one()
        policies = connection.execute(text("SELECT policyname, roles, cmd, qual, with_check FROM pg_policies WHERE schemaname='public' AND tablename=:name"), {"name": name}).all()
        if not all(flags) or len(policies) != 1:
            raise RuntimeError("Knowledge RLS missing or unexpected policies: " + name)
        policy = policies[0]
        if (policy.policyname != "d2c_tenant_" + name or policy.roles != ["public"] or policy.cmd != "ALL"
                or _normalized_policy(policy.qual) != _normalized_policy(PREDICATE)
                or _normalized_policy(policy.with_check) != _normalized_policy(PREDICATE)):
            raise RuntimeError("Knowledge tenant policy is incompatible: " + name)
        unvalidated = connection.execute(text("SELECT count(*) FROM pg_constraint WHERE conrelid=to_regclass(:name) AND NOT convalidated"), {"name": "public." + name}).scalar_one()
        if unvalidated:
            raise RuntimeError("Knowledge constraints are not validated: " + name)
        for role in roles:
            privileges = connection.execute(text(
                "SELECT has_table_privilege(:role,:name,'SELECT'), has_table_privilege(:role,:name,'INSERT'), "
                "has_table_privilege(:role,:name,'UPDATE'), has_table_privilege(:role,:name,'DELETE'), "
                "has_table_privilege(:role,:name,'TRUNCATE'), has_table_privilege(:role,:name,'REFERENCES'), "
                "has_table_privilege(:role,:name,'TRIGGER'), "
                "pg_has_role(:role,(SELECT relowner FROM pg_class WHERE oid=to_regclass(:name)),'USAGE')"
            ), {"role": role, "name": "public." + name}).one()
            if not all(privileges[:4]) or any(privileges[4:]):
                raise RuntimeError("Knowledge runtime grants are incompatible: " + role)
