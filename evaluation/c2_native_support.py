"""Inert C2 qualification support. Explicit files/namespace, never DATABASE_URL."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import pwd

NAMESPACE = 'resolv_c2'
PGDATA = '/var/lib/postgresql/resolv_c2_qualification'
CONTROL = '/run/resolv-c2'
SOCKET = CONTROL + '/socket'
RECEIPT = CONTROL + '/receipt.json'
OLD_PIN = '7725449361572733740'
DATABASES = ('resolv_be02_m3_fresh', 'resolv_be02_m3_upgrade')
ACK = 'NEW-C2-NAMESPACE-ONLY'


def require(value, message='C2 qualification guard failed'):
    if not value:
        raise RuntimeError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=False).encode()).hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'Duplicate JSON key')
        result[key] = value
    return result


def load_private(path, *, maximum=2_000_000):
    """No symlinks or group/public access; bound before JSON allocation."""
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid())
        require(stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= maximum)
        with os.fdopen(fd, 'r', encoding='utf-8', closefd=False) as stream:
            text = stream.read(maximum + 1)
        require(len(text.encode()) <= maximum)
        return json.loads(text, object_pairs_hook=_pairs,
                          parse_constant=lambda value: require(False, 'Nonfinite JSON'))
    finally:
        os.close(fd)


def write_private(path, value):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'w', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')


def receipt(path=RECEIPT):
    path = Path(path)
    require(str(path) == RECEIPT and not path.is_symlink())
    info = path.stat()
    require(info.st_uid == 0 and not info.st_mode & 0o022)
    value = json.loads(path.read_text(), object_pairs_hook=_pairs)
    require(value['version'] == 1 and value['namespace'] == NAMESPACE)
    pin = value['system_identifier']
    require(type(pin) is str and pin.isdigit() and 0 < int(pin) < 2**64 and pin != OLD_PIN)
    require(value['pgdata'] == PGDATA and value['socket'] == SOCKET)
    require_namespace(value)
    return value


def require_namespace(value):
    named = os.stat('/run/netns/' + NAMESPACE)
    current = os.stat('/proc/self/ns/net')
    expected = (value['namespace_device'], value['namespace_inode'])
    require((named.st_dev, named.st_ino) == expected and named.st_uid == 0)
    require((current.st_dev, current.st_ino) == expected)
    require(tuple(value['host_before']['host_namespace']) != expected, 'Host namespace is forbidden')
    data = os.stat(PGDATA)
    require((data.st_dev, data.st_ino) == (value['data_device'], value['data_inode']))


def native_inputs():
    """Only called by enabled fixtures/commands, never collection/import."""
    require(os.getenv('C2_NATIVE_ENABLE') == '1' and os.getenv('C2_NATIVE_ACK') == ACK)
    require_client_identity()
    control = receipt()
    actual=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    require(actual==control['source_commit'], 'Reviewed source revision mismatch')
    require(not subprocess.check_output(['git','diff','--name-only','HEAD']).strip())
    require(os.getenv('C2_NEW_CLUSTER_PIN') == control['system_identifier'])
    review = load_private(os.environ['C2_REVIEW_FILE'])
    require(digest(review) == os.environ['C2_REVIEW_SHA256'])
    require(review['operator_review'] == 'CHECKS-INDEXES-HBA-REVIEWED')
    require(review['receipt'] == control)
    from db.knowledge_worker_attestation import validate_attestation
    fresh=load_private(os.environ['C2_ATTESTATION_FILE'])
    validate_attestation(fresh, expected_system_identifier=control['system_identifier'])
    require(set(review['inventories']) == set(DATABASES))
    return control, review


def require_client_identity():
    expected=pwd.getpwnam('venkat').pw_uid
    require(os.getuid()==os.geteuid()==expected and expected!=0,
            'C2 clients must run as unprivileged venkat')
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines()
                if ':' in line)
    require(int(status['CapEff'].strip(),16)==0 and int(status['CapPrm'].strip(),16)==0,
            'C2 clients cannot retain namespace/administrator capabilities')


def profile_target(value, control):
    from controlplane.knowledge_processing.worker_security import (
        CredentialReference, ReviewedLocalWorkerProfile, TrustedWorkerTarget, WorkerResourceBounds)
    value = dict(value)
    profile = dict(value.pop('profile'))
    profile['credential'] = CredentialReference(**profile['credential'])
    profile = ReviewedLocalWorkerProfile(**profile)
    require(profile.transport == 'namespace-loopback-tcp-scram' and profile.port == 55433)
    require(profile.system_identifier == control['system_identifier'])
    require((profile.namespace_device, profile.namespace_inode) ==
            (control['namespace_device'], control['namespace_inode']))
    require((profile.host_namespace_device,profile.host_namespace_inode) ==
            tuple(control['host_before']['host_namespace']))
    value['credential'] = CredentialReference(**value['credential'])
    value['bounds'] = WorkerResourceBounds(**value['bounds'])
    return TrustedWorkerTarget(profile=profile, **value)


def inventory(conn):
    """Complete native CHECK/index definitions for all 14 tables + registry.

    Expected definitions require explicit operator review of this entire output,
    not automatic trust-on-first-use. Exact comparison has no lossy normalization.
    """
    from sqlalchemy import text
    from db.knowledge_worker_security import TABLES
    tables = [('public', name) for name in TABLES] + [('knowledge_security', 'worker_bindings')]
    result = {}
    conn.exec_driver_sql('SET LOCAL search_path=pg_catalog')
    for schema, table in tables:
        params = {'schema': schema, 'table': table}
        checks = conn.execute(text("""SELECT c.conname,pg_get_constraintdef(c.oid,false),
            c.convalidated,c.conenforced,c.conislocal,c.coninhcount,c.connoinherit,c.condeferrable,c.condeferred,pg_get_expr(c.conbin,c.conrelid,false)
            FROM pg_constraint c JOIN pg_class r ON r.oid=c.conrelid
            JOIN pg_namespace n ON n.oid=r.relnamespace
            WHERE n.nspname=:schema AND r.relname=:table AND c.contype='c'
            ORDER BY c.conname"""), params).all()
        indexes = conn.execute(text("""SELECT ni.nspname,ri.relname,am.amname,
            pg_get_indexdef(i.indexrelid,0,false),i.indisunique,i.indisprimary,
            i.indisexclusion,i.indimmediate,i.indisclustered,i.indisvalid,
            i.indcheckxmin,i.indisready,i.indislive,i.indisreplident,i.indnullsnotdistinct,
            i.indnatts,i.indnkeyatts,i.indkey::text,i.indcollation::text,
            i.indclass::text,i.indoption::text,
            ARRAY(SELECT format('%I.%I',onsp.nspname,op.opcname) FROM unnest(i.indclass::oid[]) WITH ORDINALITY oc(oid,ord) JOIN pg_opclass op ON op.oid=oc.oid JOIN pg_namespace onsp ON onsp.oid=op.opcnamespace ORDER BY oc.ord),
            ARRAY(SELECT CASE WHEN co.oid=0 THEN '-' ELSE format('%I.%I',cn.nspname,coll.collname) END FROM unnest(i.indcollation::oid[]) WITH ORDINALITY co(oid,ord) LEFT JOIN pg_collation coll ON coll.oid=co.oid LEFT JOIN pg_namespace cn ON cn.oid=coll.collnamespace ORDER BY co.ord),
            pg_get_expr(i.indexprs,i.indrelid,false),
            pg_get_expr(i.indpred,i.indrelid,false),ri.reloptions,ts.spcname
            FROM pg_index i JOIN pg_class r ON r.oid=i.indrelid
            JOIN pg_namespace n ON n.oid=r.relnamespace
            JOIN pg_class ri ON ri.oid=i.indexrelid
            JOIN pg_namespace ni ON ni.oid=ri.relnamespace JOIN pg_am am ON am.oid=ri.relam
            LEFT JOIN pg_tablespace ts ON ts.oid=ri.reltablespace
            WHERE n.nspname=:schema AND r.relname=:table ORDER BY ni.nspname,ri.relname"""), params).all()
        require(indexes, 'Incomplete native table inventory')
        result[schema + '.' + table] = {'checks': [list(x) for x in checks],
                                      'indexes': [list(x) for x in indexes]}
    return result


def owner_engine(database):
    require(database in DATABASES)
    control = receipt()
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlalchemy.pool import NullPool
    engine = create_engine(URL.create('postgresql+psycopg2', username='venkat',
        database=database, query={'host': SOCKET, 'port': '55433'}), poolclass=NullPool,
        hide_parameters=True, connect_args={'connect_timeout': 5,
        'options': '-c statement_timeout=30000 -c lock_timeout=10000 -c transaction_timeout=120000'})
    with engine.connect() as conn:
        identity = conn.execute(text("SELECT current_user,session_user,current_database(),"
            "current_setting('port'),r.rolsuper,r.rolbypassrls FROM pg_roles r "
            "WHERE r.rolname=current_user")).one()
        require(tuple(identity) == ('venkat','venkat',database,'55433',False,False))
    return engine
