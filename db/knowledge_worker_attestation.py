"""Privileged cluster evidence is separate from database-local schema verification.

This module does not connect automatically or grant administrative permissions.
Reports are trusted operator-delivered evidence, not self-authenticating tokens.
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from db.knowledge_worker_security import DATABASES, READER, ROLES, pilot_logins


def expected_hba():
    local = [('local',['all'],['postgres'],None,None,'peer'),
             ('local',['all'],['venkat'],None,None,'peer'),
             ('local',['all'],['+'+READER],None,None,'reject'),
             ('local',['all'],['all'],None,None,'reject')]
    allowed = [('host',[db],list(pilot_logins(db)),'127.0.0.1','255.255.255.255','scram-sha-256') for db in DATABASES]
    reject = [('host',['all'],[user],address,mask,'reject')
              for user in ('+'+READER,'all') for address,mask in
              [('0.0.0.0','0.0.0.0'),('::','::')]]
    return local + allowed + reject


def validate_attestation(report, *, expected_system_identifier, now=None):
    if not report or not expected_system_identifier:
        raise RuntimeError('Pilot qualification requires operator cluster/HBA attestation and a pinned cluster identity')
    required={'version','recorded_at','system_identifier','collector_superuser','collector_database','port',
              'listen_addresses','hba','hba_options','hba_errors','roles','memberships','database_privileges'}
    if not isinstance(report,dict) or not required <= report.keys():
        raise RuntimeError('Required administrative evidence missing')
    now = now or datetime.now(timezone.utc)
    try:
        recorded = datetime.fromisoformat(report['recorded_at'])
        age = now - recorded
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError('Malformed administrative evidence') from exc
    if not timedelta(0) <= age <= timedelta(minutes=15):
        raise RuntimeError('Administrative evidence expired or future-dated')
    if (report.get('version') != 1 or report.get('port') != '55433'
        or report.get('system_identifier') != expected_system_identifier
        or report.get('collector_superuser') is not True
        or report.get('collector_database') != 'postgres'
        or report.get('listen_addresses') != '127.0.0.1'):
        raise RuntimeError('Wrong dedicated pilot cluster attestation')
    actual = [tuple(r[:1]) + (r[1],r[2]) + tuple(r[3:]) for r in report.get('hba',[])]
    if actual != expected_hba() or report.get('hba_errors') is not False or report.get('hba_options') is not False:
        raise RuntimeError('Cluster HBA is not the exact home-database admission manifest')
    expected_roles = {role: db for db in DATABASES for role in pilot_logins(db)}
    roles = report.get('roles', [])
    by_name = {r['name']: r for r in roles}
    required = set(ROLES) | set(expected_roles)
    if len(roles) != len(required) or set(by_name) != required:
        raise RuntimeError('Administrative role inventory incomplete or unexpected')
    for name, role in by_name.items():
        if any(role[k] for k in ('superuser','bypassrls','createdb','createrole','replication')):
            raise RuntimeError('Administrative role has privileged flags')
        if name in ROLES:
            if role['login'] or role['inherit']:
                raise RuntimeError('Private role must be NOLOGIN NOINHERIT')
        elif not role['inherit'] or role['connection_limit'] != 2:
            raise RuntimeError('Worker role flags/connection bound mismatch')
    memberships = {tuple(r) for r in report.get('memberships', [])}
    allowed_memberships = {(READER, name, True, False, False) for name in expected_roles}
    allowed_memberships |= {(owner, 'venkat', False, True, False) for owner in ROLES if owner != READER}
    if memberships != allowed_memberships or len(memberships) != len(report.get('memberships', [])):
        raise RuntimeError('Administrative transitive/membership envelope mismatch')
    rows = report.get('database_privileges',[])
    if not rows or {r['role'] for r in rows} != set(expected_roles):
        raise RuntimeError('Administrative database privilege evidence incomplete')
    seen = set()
    databases = {r['database'] for r in rows}
    if not set(DATABASES) | {'postgres','template0','template1'} <= databases:
        raise RuntimeError('Administrative database inventory incomplete')
    for r in rows:
        key = (r['role'],r['database'])
        if key in seen:
            raise RuntimeError('Duplicate administrative database privilege evidence')
        seen.add(key)
        if r['connect'] != (r['database'] == expected_roles[r['role']]) or r['create'] or r['temporary']:
            raise RuntimeError('Worker has unrelated-database or create/temp access')
    if seen != {(role,db) for role in expected_roles for db in databases}:
        raise RuntimeError('Administrative database privilege matrix incomplete')
    return True


def collect_attestation(conn, *, expected_system_identifier):
    """Operator-only read queries. Never called by normal verify_schema or workers."""
    identity = conn.execute(text("SELECT current_user,session_user,current_database(),current_setting('port'),"
                                 "current_setting('listen_addresses'),r.rolsuper FROM pg_roles r WHERE r.rolname=current_user")).one()
    if identity[:4] != ('postgres','postgres','postgres','55433') or identity[5] is not True:
        raise RuntimeError('Collector requires explicit administrator access to new port-55433 cluster')
    system_id = str(conn.execute(text('SELECT system_identifier FROM pg_control_system()')).scalar_one())
    if system_id != expected_system_identifier:
        raise RuntimeError('Collector is not connected to the pinned dedicated cluster')
    hba = conn.execute(text('SELECT type,database,user_name,address,netmask,auth_method,options,error '
                            'FROM pg_hba_file_rules ORDER BY rule_number')).all()
    roles = conn.execute(text("SELECT rolname AS name,rolcanlogin AS login,rolinherit AS inherit,rolsuper AS superuser,"
        "rolbypassrls AS bypassrls,rolcreatedb AS createdb,rolcreaterole AS createrole,rolreplication AS replication,"
        "rolconnlimit AS connection_limit FROM pg_roles WHERE rolname LIKE 'resolv_m3%' OR rolname LIKE 'resolv_knowledge_%'")).mappings().all()
    memberships = conn.execute(text("SELECT parent.rolname,member.rolname,m.inherit_option,m.set_option,m.admin_option "
        "FROM pg_auth_members m JOIN pg_roles parent ON parent.oid=m.roleid JOIN pg_roles member ON member.oid=m.member "
        "WHERE parent.rolname LIKE 'resolv_m3%' OR parent.rolname LIKE 'resolv_knowledge_%' "
        "OR member.rolname LIKE 'resolv_m3%' OR member.rolname LIKE 'resolv_knowledge_%'")).all()
    rows = []
    for db in DATABASES:
        for role in pilot_logins(db):
            for r in conn.execute(text("SELECT datname,has_database_privilege(:role,oid,'CONNECT'),"
                "has_database_privilege(:role,oid,'CREATE'),has_database_privilege(:role,oid,'TEMPORARY') FROM pg_database"), {'role': role}).all():
                rows.append(dict(role=role,database=r[0],connect=r[1],create=r[2],temporary=r[3]))
    return dict(version=1,recorded_at=datetime.now(timezone.utc).isoformat(),system_identifier=system_id,
        collector_superuser=True,collector_database='postgres',port=identity[3],listen_addresses=identity[4],
        hba=[list(r[:6]) for r in hba],hba_options=any(r[6] for r in hba),hba_errors=any(r[7] for r in hba),
        database_privileges=rows,roles=[dict(r) for r in roles],memberships=[list(r) for r in memberships])


def require_pilot_evidence(conn, report, *, expected_system_identifier):
    from db.knowledge_worker_verification import verify_worker_security
    verify_worker_security(conn)
    return validate_attestation(report, expected_system_identifier=expected_system_identifier)


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    from sqlalchemy import create_engine
    parser = argparse.ArgumentParser(description='Read-only administrator attestation, NEW M3 pilot cluster only')
    parser.add_argument('--output', required=True)
    parser.add_argument('--expected-system-identifier', required=True)
    args = parser.parse_args()
    path = Path(args.output)
    if path.exists():
        raise SystemExit('Refusing to overwrite existing evidence')
    engine = create_engine('postgresql+psycopg2://postgres@/postgres?host=/var/run/postgresql&port=55433',
        connect_args={'connect_timeout':5,'options':'-c statement_timeout=30000 -c lock_timeout=10000 -c idle_in_transaction_session_timeout=30000 -c transaction_timeout=120000'})
    try:
        with engine.connect() as conn:
            report = collect_attestation(conn, expected_system_identifier=args.expected_system_identifier)
        with path.open('x') as handle:
            json.dump(report,handle,indent=2)
    finally:
        engine.dispose()
