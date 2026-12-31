"""007 additive sidecars. No backfill, execution, publication or legacy data mutation."""
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, inspect, text
from db.knowledge_processing_models import TABLE_NAMES, CANDIDATES
from db.knowledge_processing_guards import install_guards, guard_names
from db.migrations_v6 import PREDICATE, _runtime_roles, require_pgvector


def migrate_processing_ownership(conn):
    from db.session import Base
    import db.models
    require_pgvector(conn)
    for name,parent,fields in CANDIDATES:
        index=next(i for i in Base.metadata.tables[parent].indexes if i.name==name)
        index.create(conn,checkfirst=True)
    Base.metadata.create_all(conn,tables=[Base.metadata.tables[name] for name in TABLE_NAMES])
    install_guards(conn)
    if conn.dialect.name=='postgresql':
        for name in TABLE_NAMES:
            conn.exec_driver_sql(f'ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY')
            conn.exec_driver_sql(f'ALTER TABLE public.{name} FORCE ROW LEVEL SECURITY')
            conn.exec_driver_sql(f'CREATE POLICY d2c_tenant_{name} ON public.{name} USING ({PREDICATE}) WITH CHECK ({PREDICATE})')
            conn.exec_driver_sql(f'REVOKE ALL ON public.{name} FROM PUBLIC')
            for role in _runtime_roles(conn):
                conn.exec_driver_sql(f'REVOKE ALL ON public.{name} FROM {role}')
                conn.exec_driver_sql(f'GRANT SELECT ON public.{name} TO {role}')
        for name in guard_names():
            conn.exec_driver_sql(f'REVOKE ALL ON FUNCTION public.{name}_fn() FROM PUBLIC')


def verify_processing_ownership(conn):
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
            flags=conn.execute(text('SELECT relrowsecurity,relforcerowsecurity FROM pg_class WHERE oid=to_regclass(:table)'),{'table':'public.'+name}).one()
            policies=conn.execute(text("SELECT policyname,roles,cmd,qual,with_check FROM pg_policies WHERE schemaname='public' AND tablename=:name"),{'name':name}).all()
            if (not all(flags) or len(policies)!=1 or policies[0].policyname!='d2c_tenant_'+name
                or policies[0].roles!=['public'] or policies[0].cmd!='ALL'
                or _normalized_policy(policies[0].qual)!=_normalized_policy(PREDICATE)
                or _normalized_policy(policies[0].with_check)!=_normalized_policy(PREDICATE)):
                raise RuntimeError('M2 RLS incompatible: '+name)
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
