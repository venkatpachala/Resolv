"""Read-only 008 verifier. Forward copies retain 006/007 checks; policy composition is explicit.

No filtered/fake catalogs or verification DDL. Cluster attestation is separate.
"""
import re
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, inspect, text
from db.knowledge_models import TABLES
from db.migrations_v6 import require_pgvector, _runtime_roles, PREDICATE, _normalized_policy
from db.knowledge_processing_models import TABLE_NAMES, CANDIDATES
from db.knowledge_processing_guards import guard_names
from db.knowledge_worker_security import (
    WORKER_COLUMNS, READER, OWNER, HELPER_OWNER, ROLES, REGISTRY_SQL, GUARD_SQL, SCOPE_SQL,
    require_postgresql, pilot_logins, BLOCKED_CATALOG_ROUTINES, REGISTRY_CHECK_NAMES,
)


# Historical 003 policies intentionally differ from 006/007 in WITH CHECK.
# Closed manifest: never infer a policy family from an unreviewed relation name.
_LEGACY_CHECK = "tenant_id = current_setting('app.tenant_id', true)"
ORIGINAL_POLICY_MANIFEST = {
    'knowledge_documents': (PREDICATE, _LEGACY_CHECK),
    'knowledge_versions': (PREDICATE, _LEGACY_CHECK),
    'knowledge_snapshots': (PREDICATE, _LEGACY_CHECK),
    'knowledge_contents': (PREDICATE, _LEGACY_CHECK),
    'knowledge_processing_jobs': (PREDICATE, PREDICATE),
    'knowledge_index_runs': (PREDICATE, PREDICATE),
    'knowledge_chunks': (PREDICATE, PREDICATE),
    'knowledge_embeddings': (PREDICATE, PREDICATE),
    'knowledge_processing_requests': (PREDICATE, PREDICATE),
    'knowledge_processing_job_state': (PREDICATE, PREDICATE),
    'knowledge_processing_attempts': (PREDICATE, PREDICATE),
    'knowledge_processing_budget_reservations': (PREDICATE, PREDICATE),
    'knowledge_index_run_builds': (PREDICATE, PREDICATE),
    'knowledge_embedding_artifacts': (PREDICATE, PREDICATE),
}


def verify_policies(conn, table):
    if table not in ORIGINAL_POLICY_MANIFEST:
        raise RuntimeError("008 unreviewed policy relation: " + table)
    expected_using, expected_check = ORIGINAL_POLICY_MANIFEST[table]
    flags = conn.execute(text('SELECT relrowsecurity,relforcerowsecurity FROM pg_class '
                              'WHERE oid=to_regclass(:table)'), {'table': 'public.' + table}).one()
    rows = conn.execute(text("SELECT policyname,roles,cmd,qual,with_check,permissive FROM pg_policies "
                             "WHERE schemaname='public' AND tablename=:table"), {'table': table}).mappings().all()
    by_name = {r['policyname']: r for r in rows}
    old = 'd2c_tenant_' + table
    if not all(flags) or set(by_name) != {old, 'knowledge_worker_bound_v1'}:
        raise RuntimeError('008 exact forced policy inventory mismatch: ' + table)
    original = by_name[old]
    if (original['roles'] != ['public'] or original['cmd'] != 'ALL' or original['permissive'] != 'PERMISSIVE'
        or _normalized_policy(original['qual']) != _normalized_policy(expected_using)
        or _normalized_policy(original['with_check']) != _normalized_policy(expected_check)):
        raise RuntimeError('008 original permissive tenant policy changed: ' + table)
    worker = by_name['knowledge_worker_bound_v1']
    # PostgreSQL deparses a scalar subselect with an optional generated alias.
    expected = "tenant_id=(SELECT s.tenant_id FROM knowledge_security.worker_scope_v1() s) AND tenant_id=NULLIF(current_setting('app.tenant_id',true),'')"
    def normalize(value):
        value = re.sub(r'\bAS\s+s\b', 's', value or '', flags=re.I)
        value = re.sub(r'\bs\s*\(\s*tenant_id\s*,\s*login_oid\s*,\s*binding_generation\s*\)', 's', value, flags=re.I)
        value = value.replace('pg_catalog.', '')
        return _normalized_policy(value)
    if (worker['roles'] != [READER] or worker['cmd'] != 'ALL' or worker['permissive'] != 'RESTRICTIVE'
        or normalize(worker['qual']) != normalize(expected)
        or normalize(worker['with_check']) != normalize(expected)):
        raise RuntimeError('008 restrictive binding policy changed: ' + table)


def verify_legacy_006(connection):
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
        verify_policies(connection, name)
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


def verify_legacy_007(conn):
    from db.session import Base
    from db.migrations_v6 import _normalized_policy
    require_pgvector(conn)
    inspector=inspect(conn)
    for name,parent,fields in CANDIDATES:
        if not any(i['name']==name and i['unique'] and tuple(i['column_names'])==fields for i in inspector.get_indexes(parent)):
            raise RuntimeError('M2 candidate key missing: '+name)
    for name in TABLE_NAMES:
        table=Base.metadata.tables[name]
        columns={item['name']:item for item in inspector.get_columns(name)}
        if any(c.name not in columns or columns[c.name]['nullable']!=c.nullable for c in table.columns):
            raise RuntimeError('M2 column missing/incompatible: '+name)
        actual_fks=inspector.get_foreign_keys(name)
        uniques={tuple(item['column_names']) for item in inspector.get_unique_constraints(name)}
        checks={item['name'] for item in inspector.get_check_constraints(name)}
        for constraint in table.constraints:
            if isinstance(constraint,ForeignKeyConstraint):
                elements=list(constraint.elements)
                if not any(item['constrained_columns']==list(constraint.column_keys)
                    and item['referred_table']==elements[0].column.table.name
                    and item['referred_columns']==[e.column.name for e in elements]
                    and item.get('options',{}).get('deferrable') is True
                    and item.get('options',{}).get('initially','').upper()=='DEFERRED'
                    and item.get('options',{}).get('ondelete','NO ACTION').upper()=='NO ACTION'
                    and item.get('options',{}).get('onupdate','NO ACTION').upper()=='NO ACTION'
                    for item in actual_fks):
                    raise RuntimeError('M2 deferred foreign key missing: '+constraint.name)
            elif isinstance(constraint,UniqueConstraint) and tuple(constraint.columns.keys()) not in uniques:
                raise RuntimeError('M2 unique constraint missing: '+constraint.name)
            elif isinstance(constraint,CheckConstraint) and constraint.name not in checks:
                raise RuntimeError('M2 check constraint missing: '+constraint.name)
        if conn.dialect.name=='postgresql':
            verify_policies(conn, name)
            for role in _runtime_roles(conn):
                privileges=conn.execute(text("SELECT has_table_privilege(:role,:table,'SELECT'),has_table_privilege(:role,:table,'INSERT'),has_table_privilege(:role,:table,'UPDATE'),has_table_privilege(:role,:table,'DELETE'),has_table_privilege(:role,:table,'TRUNCATE'),has_table_privilege(:role,:table,'REFERENCES'),has_table_privilege(:role,:table,'TRIGGER'),pg_has_role(:role,(SELECT relowner FROM pg_class WHERE oid=to_regclass(:table)),'USAGE')"),{'role':role,'table':'public.'+name}).one()
                if not privileges[0] or any(privileges[1:]):
                    raise RuntimeError('M2 runtime must be read-only: '+role)
            if conn.execute(text('SELECT count(*) FROM pg_constraint WHERE conrelid=to_regclass(:table) AND NOT convalidated'),{'table':'public.'+name}).scalar_one():
                raise RuntimeError('M2 unvalidated constraint')
    partials={i['name']:i for i in inspector.get_indexes('knowledge_processing_attempts')}
    for name,state in [('uq_kpa_running','running'),('uq_kpa_succeeded','succeeded')]:
        item=partials.get(name)
        if not item or not item['unique'] or item['column_names']!=['tenant_id','job_id']:
            raise RuntimeError('M2 attempt partial unique index missing')
        predicate=str(item.get('dialect_options',{}).get(conn.dialect.name+'_where',''))
        if state not in predicate or 'state' not in predicate:
            raise RuntimeError('M2 partial uniqueness predicate missing')
    if conn.dialect.name=='sqlite':
        present={row[0] for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='trigger'")}
    else:
        present={row[0] for row in conn.exec_driver_sql("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O'")}
        functions=conn.execute(text("SELECT p.proname,p.prosecdef,p.proconfig,p.proowner=c.relowner FROM pg_proc p JOIN pg_trigger t ON t.tgfoid=p.oid JOIN pg_class c ON c.oid=t.tgrelid WHERE NOT t.tgisinternal AND t.tgname LIKE 'm2_%'")).all()
        if len(functions)!=len(guard_names()) or any(r[1] or r[2]!=['search_path=pg_catalog, public'] or not r[3] for r in functions):
            raise RuntimeError('M2 guard function security incompatible')
    if not set(guard_names())<=present:
        raise RuntimeError('M2 immutability/execution guard missing or disabled')



def verify_worker_columns(conn, role=READER):
    """Batch effective privileges per relation; no grant/column is hidden by caller filters."""
    relations = conn.execute(text("SELECT c.oid,n.nspname,c.relname,c.relkind,c.relowner "
        "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%' "
        "AND c.relkind IN ('r','p','v','m','f','S')")).mappings().all()
    for relation in relations:
        params={'role':role,'oid':relation['oid'],'owner':relation['relowner']}
        if conn.execute(text("SELECT pg_has_role(:role,CAST(:owner AS oid),'USAGE')"),params).scalar_one():
            raise RuntimeError('008 worker inherits object ownership')
        if relation['relkind']=='S':
            expressions=["has_sequence_privilege(:role,CAST(:oid AS oid),'"+verb+"')" for verb in ('USAGE','SELECT','UPDATE')]
            if any(conn.execute(text('SELECT '+','.join(expressions)),params).one()):
                raise RuntimeError('008 worker sequence privilege')
            continue
        verbs=('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
        expressions=["has_table_privilege(:role,CAST(:oid AS oid),'"+verb+"')" for verb in verbs]
        if any(conn.execute(text('SELECT '+','.join(expressions)),params).one()):
            raise RuntimeError('008 worker has table-wide privilege')
        allowed=set(WORKER_COLUMNS.get(relation['relname'],())) if relation['nspname']=='public' else set()
        column_verbs=('SELECT','INSERT','UPDATE','REFERENCES','SELECT WITH GRANT OPTION',
                      'INSERT WITH GRANT OPTION','UPDATE WITH GRANT OPTION','REFERENCES WITH GRANT OPTION')
        expressions=["has_column_privilege(:role,CAST(:oid AS oid),attnum,'"+verb+"')" for verb in column_verbs]
        rows=conn.execute(text('SELECT attname,'+','.join(expressions)+
            ' FROM pg_attribute WHERE attrelid=CAST(:oid AS oid) AND attnum>0 AND NOT attisdropped'),params).all()
        if not allowed <= {r[0] for r in rows}:
            raise RuntimeError('008 allowlisted column missing')
        for row in rows:
            if tuple(row[1:]) != (row[0] in allowed,False,False,False,False,False,False,False):
                raise RuntimeError('008 effective worker column privilege/grant option mismatch')



def verify_private_roles(conn):
    for role in ROLES:
        row = conn.execute(text('SELECT rolcanlogin,rolinherit,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole,rolreplication '
                                'FROM pg_roles WHERE rolname=:role'), {'role': role}).one_or_none()
        if row is None or any(row):
            raise RuntimeError('008 private role flags changed')
        if conn.execute(text('SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member '
                             'WHERE r.rolname=:role'), {'role': role}).scalar_one():
            raise RuntimeError('008 private role has parent membership')
    for role in (READER, HELPER_OWNER):
        if conn.execute(text("SELECT has_schema_privilege(:role,'knowledge_security','CREATE')"), {'role': role}).scalar_one():
            raise RuntimeError('008 reader/helper retains private schema CREATE')
    for name in conn.execute(text("SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' AND nspname<>'information_schema'")).scalars():
        if name not in ('public','knowledge_security'):
            raise RuntimeError('008 unreviewed application schema')
        if conn.execute(text("SELECT has_schema_privilege(:reader,:schema,'CREATE')"),
                        {'reader': READER,'schema': name}).scalar_one():
            raise RuntimeError('008 worker schema CREATE privilege')
    if conn.execute(text("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='knowledge_security'")).scalar_one() != OWNER:
        raise RuntimeError('008 private schema ownership changed')


# (column, pg_catalog type name, atttypmod, attnotnull) in physical order.
REGISTRY_NATIVE_COLUMNS = (
    ('login_oid', 'oid', -1, True),
    ('login_name', 'name', -1, True),
    ('tenant_id', 'varchar', 68, True),
    ('binding_generation', 'int8', -1, True),
    ('predecessor_login_oid', 'oid', -1, False),
    ('issue_reason', 'text', -1, True),
    ('change_ref', 'varchar', 132, True),
    ('created_at', 'timestamptz', -1, True),
    ('created_by', 'name', -1, True),
    ('valid_until', 'timestamptz', -1, True),
    ('state', 'text', -1, True),
    ('revoked_at', 'timestamptz', -1, False),
    ('revoked_by', 'name', -1, False),
    ('revoke_reason', 'text', -1, False),
)


def verify_registry_columns(conn):
    """Check exact native identity; reflection maps NAME to generic VARCHAR.

    Resolve the relation through its namespace OID, independent of search_path
    and private-schema USAGE. Include dropped attributes to reject substitutions
    and physical gaps rather than hiding them in a name-keyed dictionary.
    """
    rows = conn.execute(text(
        "SELECT a.attnum,a.attname,tn.nspname,t.typname,t.typtype,"
        "a.atttypmod,a.attnotnull,a.attisdropped "
        "FROM pg_catalog.pg_class c "
        "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace "
        "JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid "
        "LEFT JOIN pg_catalog.pg_type t ON t.oid=a.atttypid "
        "LEFT JOIN pg_catalog.pg_namespace tn ON tn.oid=t.typnamespace "
        "WHERE n.nspname='knowledge_security' AND c.relname='worker_bindings' "
        "AND c.relkind='r' AND a.attnum>0 ORDER BY a.attnum"
    )).all()
    expected = [(i, name, 'pg_catalog', native, 'b', typmod, notnull, False)
                for i, (name, native, typmod, notnull)
                in enumerate(REGISTRY_NATIVE_COLUMNS, 1)]
    if [tuple(row) for row in rows] != expected:
        raise RuntimeError('008 registry columns/types/nullability mismatch')


def verify_registry_foreign_keys(conn):
    """Require exact PG18 retention FKs, independent of deparser/search_path.

    SQLAlchemy's ignore_search_path reflection can label a public target with
    the source's private schema. Resolve both expected relation OIDs directly,
    then compare native FK identities, ordered attributes and semantic flags.
    Keep rows as a list: a set/dictionary would hide duplicate constraints.
    """
    registry_oid, tenants_oid = conn.execute(text(
        "SELECT "
        "(SELECT c.oid FROM pg_catalog.pg_class c "
        "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname='knowledge_security' AND c.relname='worker_bindings' AND c.relkind='r'),"
        "(SELECT c.oid FROM pg_catalog.pg_class c "
        "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname='public' AND c.relname='tenants' AND c.relkind='r')"
    )).one()
    if registry_oid is None or tenants_oid is None or registry_oid == tenants_oid:
        raise RuntimeError('008 registry retention FK relation identity mismatch')
    rows = conn.execute(text(
        "SELECT k.conname,k.conrelid,sn.nspname,src.relname,src.relkind,"
        "k.confrelid,rn.nspname,dst.relname,dst.relkind,"
        "ARRAY(SELECT a.attname FROM pg_catalog.unnest(k.conkey) WITH ORDINALITY x(num,ord) "
        "LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid=k.conrelid "
        "AND a.attnum=x.num AND a.attnum>0 AND NOT a.attisdropped ORDER BY x.ord),"
        "ARRAY(SELECT a.attname FROM pg_catalog.unnest(k.confkey) WITH ORDINALITY x(num,ord) "
        "LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid=k.confrelid "
        "AND a.attnum=x.num AND a.attnum>0 AND NOT a.attisdropped ORDER BY x.ord),"
        "k.confupdtype,k.confdeltype,k.confmatchtype,k.condeferrable,k.condeferred,"
        "k.convalidated,k.conenforced,k.conislocal,k.coninhcount,k.connoinherit,k.conparentid "
        "FROM pg_catalog.pg_constraint k "
        "JOIN pg_catalog.pg_class src ON src.oid=k.conrelid "
        "JOIN pg_catalog.pg_namespace sn ON sn.oid=src.relnamespace "
        "LEFT JOIN pg_catalog.pg_class dst ON dst.oid=k.confrelid "
        "LEFT JOIN pg_catalog.pg_namespace rn ON rn.oid=dst.relnamespace "
        "WHERE k.conrelid=CAST(:registry_oid AS oid) AND k.contype='f' ORDER BY k.conname"
    ), {'registry_oid': registry_oid}).all()
    # NO ACTION, SIMPLE, nondeferrable/immediate, validated/enforced, local,
    # no inherited copies, NO INHERIT and no parent constraint (PG18).
    semantics = ('a', 'a', 's', False, False, True, True, True, 0, True, 0)
    expected = [
        ('worker_bindings_tenant_id_fkey', registry_oid, 'knowledge_security', 'worker_bindings', 'r',
         tenants_oid, 'public', 'tenants', 'r', ['tenant_id'], ['id'], *semantics),
        ('worker_bindings_tenant_id_predecessor_login_oid_fkey', registry_oid,
         'knowledge_security', 'worker_bindings', 'r', registry_oid, 'knowledge_security',
         'worker_bindings', 'r', ['tenant_id', 'predecessor_login_oid'], ['tenant_id', 'login_oid'],
         *semantics),
    ]
    if [tuple(row) for row in rows] != expected:
        raise RuntimeError('008 registry retention FK mismatch')


def verify_registry(conn):
    inspector = inspect(conn)
    verify_registry_columns(conn)
    if inspector.get_pk_constraint('worker_bindings', schema='knowledge_security')['constrained_columns'] != ['login_oid']:
        raise RuntimeError('008 registry primary key mismatch')
    unique = {tuple(r['column_names']) for r in inspector.get_unique_constraints('worker_bindings', schema='knowledge_security')}
    if unique != {('login_name',),('tenant_id','login_oid'),('tenant_id','binding_generation')}:
        raise RuntimeError('008 registry uniqueness mismatch')
    verify_registry_foreign_keys(conn)
    indexes = inspector.get_indexes('worker_bindings', schema='knowledge_security')
    if not any(r['name']=='ix_worker_bindings_tenant_state' and r['column_names']==['tenant_id','state'] and not r['unique'] for r in indexes):
        raise RuntimeError('008 registry tenant/state index mismatch')
    checks = {r['name'] for r in inspector.get_check_constraints('worker_bindings', schema='knowledge_security')}
    verify_registry_check_inventory(checks)
    flags = conn.execute(text("SELECT relrowsecurity,relforcerowsecurity,pg_get_userbyid(relowner) FROM pg_class "
                              "WHERE oid=(SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='knowledge_security' AND c.relname='worker_bindings')")).one()
    if flags != (True,True,OWNER):
        raise RuntimeError('008 registry ownership/RLS mismatch')
    policies = conn.execute(text("SELECT policyname,roles,cmd,qual,with_check,permissive FROM pg_policies "
                                 "WHERE schemaname='knowledge_security' AND tablename='worker_bindings'")).mappings().all()
    verify_registry_policies(policies)
    if conn.execute(text("SELECT count(*) FROM pg_constraint WHERE conrelid=(SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='knowledge_security' AND c.relname='worker_bindings') AND NOT convalidated")).scalar_one():
        raise RuntimeError('008 registry unvalidated constraint')


def verify_registry_check_inventory(names):
    """Named table constraints only; policy SQL is not a table constraint manifest."""
    if set(names) != REGISTRY_CHECK_NAMES:
        raise RuntimeError('008 registry CHECK inventory mismatch')


def verify_registry_policies(policies):
    """RLS policy definitions are checked independently of table CHECK names."""
    by_name = {r['policyname']:r for r in policies}
    self_expression = "state='active' AND login_name=SESSION_USER AND login_oid=(SELECT r.oid FROM pg_roles r WHERE r.rolname=SESSION_USER)"
    def norm(s):
        return _normalized_policy(re.sub(r'\bAS\s+r\b','r',(s or '').replace('pg_catalog.',''),flags=re.I)).replace('::name','')
    if set(by_name) != {'binding_owner','binding_self'}:
        raise RuntimeError('008 registry policy inventory mismatch')
    owner,self_policy = by_name['binding_owner'],by_name['binding_self']
    if (owner['roles'] != [OWNER] or owner['cmd'] != 'ALL' or owner['permissive'] != 'PERMISSIVE'
        or norm(owner['qual']) != 'true' or norm(owner['with_check']) != 'true'
        or self_policy['roles'] != [HELPER_OWNER] or self_policy['cmd'] != 'SELECT'
        or self_policy['permissive'] != 'PERMISSIVE' or norm(self_policy['qual']) != norm(self_expression)
        or self_policy['with_check'] is not None):
        raise RuntimeError('008 registry policy definition mismatch')


def verify_functions(conn):
    expected = {'guard_worker_binding_v1': (OWNER,False,'v',GUARD_SQL,'$guard$'),
                'worker_scope_v1': (HELPER_OWNER,True,'s',SCOPE_SQL,'$scope$')}
    rows = conn.execute(text("SELECT p.oid,p.proname,pg_get_userbyid(p.proowner) AS owner,p.prosecdef,p.provolatile,"
        "p.proconfig,p.prosrc,p.pronargs,p.proleakproof,p.proparallel,p.proretset,p.prorettype,p.proallargtypes,p.proargmodes,p.proargnames FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
        "WHERE n.nspname='knowledge_security'")).mappings().all()
    if len(rows) != 2 or {r['proname'] for r in rows} != set(expected):
        raise RuntimeError('008 helper overload or function inventory drift')
    for row in rows:
        owner,definer,volatility,sql,delimiter = expected[row['proname']]
        if row['proname']=='worker_scope_v1':
            if (not row['proretset'] or row['prorettype']!=2249 or row['proallargtypes']!=[1043,26,20]
                or row['proargmodes']!=['t','t','t'] or row['proargnames']!=['tenant_id','login_oid','binding_generation']):
                raise RuntimeError('008 helper return signature changed')
        elif row['prorettype']!=2279 or row['proretset']:
            raise RuntimeError('008 registry guard return signature changed')
        body = sql.split(delimiter)[1].strip()
        if (row['owner'] != owner or row['prosecdef'] != definer or row['provolatile'] != volatility
            or row['proconfig'] != ['search_path=pg_catalog, pg_temp']
            or row['prosrc'].strip() != body or row['pronargs'] != 0 or row['proleakproof']
            or row['proparallel'] != 'u'):
            raise RuntimeError('008 helper definition/security drift')
    triggers = conn.execute(text("SELECT t.tgname,t.tgenabled,t.tgtype,p.proname FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid "
        "WHERE t.tgrelid=(SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='knowledge_security' AND c.relname='worker_bindings') AND NOT t.tgisinternal")).all()
    if set(triggers) != {('binding_row_guard','O',31,'guard_worker_binding_v1'),
                         ('binding_truncate_guard','O',34,'guard_worker_binding_v1')}:
        raise RuntimeError('008 registry guard drift')
    # Effective callable application routines, including inherited/PUBLIC grants.
    for row in conn.execute(text("SELECT p.oid,n.nspname,p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
                                 "WHERE n.nspname NOT IN ('pg_catalog','information_schema') OR "
        "(n.nspname='pg_catalog' AND p.proname=ANY(CAST(:blocked AS text[])))"),
        {'blocked': list(BLOCKED_CATALOG_ROUTINES)}).all():
        allowed = row[1:] == ('knowledge_security','worker_scope_v1')
        database = conn.execute(text('SELECT current_database()')).scalar_one()
        for role in (READER, *pilot_logins(database)):
            actual = conn.execute(text('SELECT has_function_privilege(:role,CAST(:oid AS oid),\'EXECUTE\')'),
                                  {'role': role,'oid': row[0]}).scalar_one()
            if actual != allowed:
                raise RuntimeError('008 worker callable routine drift')


def verify_worker_security(conn):
    """Database-local verification only. This never certifies cluster/HBA readiness."""
    require_postgresql(conn)
    # Standalone callers must register canonical FK parents and candidate keys.
    import db.models  # noqa: F401
    verify_legacy_006(conn)
    verify_legacy_007(conn)
    for table in WORKER_COLUMNS:
        if table not in TABLES and table not in TABLE_NAMES:
            verify_policies(conn, table)
    if conn.execute(text('SELECT count(*) FROM pg_largeobject_metadata')).scalar_one():
        raise RuntimeError('008 pilot permits no large-object payload storage')
    verify_private_roles(conn)
    verify_registry(conn)
    verify_functions(conn)
    verify_worker_columns(conn)
    for role in verify_login_roles(conn):
        verify_worker_columns(conn, role)
    verify_default_privileges(conn)


def verify_default_privileges(conn):
    creators = {OWNER, HELPER_OWNER, conn.execute(text("SELECT pg_get_userbyid(relowner) FROM pg_class "
                                                     "WHERE oid='public.knowledge_processing_jobs'::regclass")).scalar_one()}
    global_routine_overrides = set(conn.execute(text("SELECT pg_get_userbyid(defaclrole) FROM pg_default_acl "
                                                    "WHERE defaclnamespace=0 AND defaclobjtype='f'")).scalars())
    if not creators <= global_routine_overrides:
        raise RuntimeError('008 required per-creator global routine default overrides missing')
    bad = conn.execute(text("SELECT count(*) FROM pg_default_acl d CROSS JOIN LATERAL aclexplode(d.defaclacl) a "
        "WHERE (a.grantee=(SELECT oid FROM pg_roles WHERE rolname=:reader)) OR "
        "(a.grantee=0 AND d.defaclobjtype IN ('r','S','f','L'))"), {'reader': READER}).scalar_one()
    if bad:
        raise RuntimeError('008 unsafe PUBLIC/worker default privileges')


def verify_login_roles(conn):
    database=conn.execute(text('SELECT current_database()')).scalar_one()
    names=pilot_logins(database)
    for role in names:
        row=conn.execute(text('SELECT oid,rolinherit,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole,rolreplication,rolconnlimit '
                              'FROM pg_roles WHERE rolname=:role'),{'role':role}).one_or_none()
        if row is None or not row[1] or any(row[2:7]) or row[7]!=2:
            raise RuntimeError('008 pilot login flags or provisioning incomplete')
        parents=conn.execute(text('SELECT r.rolname,m.inherit_option,m.set_option,m.admin_option '
            'FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid WHERE m.member=:oid'),{'oid':row[0]}).all()
        for schema in ('public','knowledge_security'):
            if conn.execute(text("SELECT has_schema_privilege(:role,:schema,'CREATE')"), {'role':role,'schema':schema}).scalar_one():
                raise RuntimeError('008 pilot login schema CREATE privilege')
        if parents!=[(READER,True,False,False)]:
            raise RuntimeError('008 pilot login membership not exact')
        if conn.execute(text('SELECT count(*) FROM pg_auth_members WHERE roleid=:oid'),{'oid':row[0]}).scalar_one():
            raise RuntimeError('008 worker identity is granted to another principal')
    return names
