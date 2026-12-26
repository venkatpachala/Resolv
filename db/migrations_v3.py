"""Forward migration 003. Leaves applied SQL001 and Python002 unchanged."""
from sqlalchemy import inspect, text, MetaData, Table, select


def migrate_integrity(conn):
    from db.models import KnowledgeDocumentRow, KnowledgeVersionRow
    # Previously unversioned repairs now execute only as part of this revision.
    columns = {c['name'] for c in inspect(conn).get_columns('tenants')}
    for name in ('live_enabled_at', 'purge_requested_at'):
        if name not in columns:
            conn.execute(text(f'ALTER TABLE tenants ADD COLUMN {name} TIMESTAMP'))
    if conn.dialect.name == 'postgresql':
        for name in ('message', 'response'):
            conn.execute(text(f'ALTER TABLE interactions ALTER COLUMN {name} DROP NOT NULL'))
    else:
        info = inspect(conn).get_columns('interactions')
        if any(not c['nullable'] for c in info if c['name'] in {'message', 'response'}):
            original = Table('interactions', MetaData(), autoload_with=conn)
            replacement = original.to_metadata(MetaData(), name='interactions__nullable')
            for name in ('message', 'response'):
                replacement.c[name].nullable = True
            saved_indexes = [r[0] for r in conn.execute(text("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='interactions' AND sql IS NOT NULL"))]
            replacement.indexes.clear()
            replacement.create(conn)
            conn.execute(replacement.insert().from_select(list(original.c.keys()), select(original)))
            original.drop(conn)
            conn.exec_driver_sql('ALTER TABLE interactions__nullable RENAME TO interactions')
            for sql in saved_indexes:
                conn.exec_driver_sql(sql)
    KnowledgeDocumentRow.__table__.create(conn, checkfirst=True)
    KnowledgeVersionRow.__table__.create(conn, checkfirst=True)
    # Existing snapshots are separate stable documents. Never guess relationships.
    snapshots = list(conn.execute(text('SELECT id, tenant_id, filename, status, created_at FROM knowledge_snapshots')).mappings())
    for row in snapshots:
        if conn.execute(text('SELECT id FROM knowledge_versions WHERE id=:id'), {'id': row['id']}).first():
            continue
        content = conn.execute(text('SELECT sha256, pdf FROM knowledge_contents WHERE id=:id AND tenant_id=:tenant'), {'id': row['id'], 'tenant': row['tenant_id']}).mappings().first()
        conn.execute(text('INSERT INTO knowledge_documents (id,tenant_id,title,active_version_id,revision,deleted,created_at) VALUES (:id,:tenant,:title,:active,1,:deleted,:created)'),
            {'id': row['id'], 'tenant': row['tenant_id'], 'title': row['filename'], 'active': row['id'] if row['status']=='ingested' and content else None, 'deleted': row['status']=='deleted', 'created': row['created_at']})
        conn.execute(text('INSERT INTO knowledge_versions (id,tenant_id,document_id,source_type,content_digest,created_at) VALUES (:id,:tenant,:id,:source,:digest,:created)'),
            {'id': row['id'], 'tenant': row['tenant_id'], 'source': 'pdf' if content and content['pdf'] else 'text' if content else 'unknown', 'digest': content['sha256'] if content else None, 'created': row['created_at']})
    for name, table, columns in (
        ('ix_cases_inbox_page', 'cases', 'tenant_id, provenance, created_at, case_id'),
        ('ix_messages_case_history', 'messages', 'case_id, id'),
        ('ix_knowledge_active', 'knowledge_snapshots', 'tenant_id, status, created_at'),
        ('ix_outbox_pending', 'delivery_outbox', 'tenant_id, status, available_at'),
        ('ix_chat_receipt_scope', 'chat_receipts', 'tenant_id, session_id, created_at')):
        conn.execute(text(f'CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})'))
    for table in ('customer_sessions','sessions','cases','messages','interactions','workflow_runs','delivery_outbox'):
        if conn.execute(text(f"SELECT COUNT(*) FROM {table} WHERE provenance NOT IN ('LIVE','TEST','LEGACY') OR provenance IS NULL")).scalar_one():
            raise RuntimeError('Invalid historical provenance; explicit reconciliation required')
        if conn.dialect.name == 'postgresql':
            conn.execute(text(f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_provenance CHECK (provenance IN ('LIVE','TEST','LEGACY'))"))
        else:
            for operation in ('INSERT', 'UPDATE'):
                conn.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS ck_{table}_provenance_{operation.lower()} BEFORE {operation} ON {table} WHEN NEW.provenance NOT IN ('LIVE','TEST','LEGACY') OR NEW.provenance IS NULL BEGIN SELECT RAISE(ABORT, 'invalid provenance'); END")
            conn.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_provenance BEFORE UPDATE OF provenance ON {table} WHEN NEW.provenance != OLD.provenance BEGIN SELECT RAISE(ABORT, 'provenance is immutable'); END")
    for query in (
        "SELECT count(*) FROM cases c LEFT JOIN sessions s ON s.session_id=c.session_id WHERE s.session_id IS NULL OR c.tenant_id<>s.tenant_id OR c.customer_id<>s.customer_id OR c.provenance<>s.provenance",
        "SELECT count(*) FROM workflow_runs w LEFT JOIN cases c ON c.case_id=w.case_id WHERE c.case_id IS NULL OR w.tenant_id<>c.tenant_id OR w.provenance<>c.provenance",
    ):
        if conn.execute(text(query)).scalar_one():
            raise RuntimeError('Historical parent association requires reconciliation before migration')
    from db.rls import apply_tenant_rls
    apply_tenant_rls(connection=conn)
    if conn.dialect.name == 'postgresql':
        conn.execute(text("""CREATE OR REPLACE FUNCTION resolv_immutable_provenance() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF NEW.provenance IS DISTINCT FROM OLD.provenance THEN RAISE EXCEPTION 'provenance is immutable'; END IF; RETURN NEW; END $$"""))
        for table in ('customer_sessions','sessions','cases','messages','interactions','workflow_runs','delivery_outbox'):
            conn.execute(text(f'CREATE TRIGGER immutable_provenance BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION resolv_immutable_provenance()'))
    if conn.dialect.name == 'postgresql':
        conn.execute(text("""CREATE OR REPLACE FUNCTION resolv_parent_integrity() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE p_tenant text; p_provenance text; p_customer text; p_session text;
        BEGIN
          IF TG_TABLE_NAME='cases' THEN
            SELECT tenant_id, provenance, customer_id INTO p_tenant,p_provenance,p_customer FROM sessions WHERE session_id=NEW.session_id;
            IF p_tenant IS NULL OR p_tenant<>NEW.tenant_id OR p_provenance<>NEW.provenance OR p_customer<>NEW.customer_id THEN RAISE EXCEPTION 'invalid case parent'; END IF;
          ELSIF TG_TABLE_NAME='workflow_runs' THEN
            SELECT tenant_id, provenance INTO p_tenant,p_provenance FROM cases WHERE case_id=NEW.case_id;
            IF p_tenant IS NULL OR p_tenant<>NEW.tenant_id OR p_provenance<>NEW.provenance THEN RAISE EXCEPTION 'invalid workflow parent'; END IF;
          ELSIF TG_TABLE_NAME='messages' THEN
            SELECT provenance INTO p_provenance FROM sessions WHERE session_id=NEW.session_id;
            IF p_provenance IS NULL OR p_provenance<>NEW.provenance THEN RAISE EXCEPTION 'invalid message parent'; END IF;
            IF NEW.case_id IS NOT NULL THEN
              SELECT session_id INTO p_session FROM cases WHERE case_id=NEW.case_id;
              IF p_session IS NULL OR p_session<>NEW.session_id THEN RAISE EXCEPTION 'invalid message case'; END IF;
            END IF;
          END IF;
          RETURN NEW;
        END $$"""))
        for table in ('cases','workflow_runs','messages'):
            conn.execute(text(f'CREATE TRIGGER parent_integrity BEFORE INSERT OR UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION resolv_parent_integrity()'))
        conn.execute(text("""CREATE OR REPLACE FUNCTION resolv_immutable_content() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'knowledge content is immutable'; END $$"""))
        for table in ('knowledge_versions','knowledge_contents'):
            conn.execute(text(f'CREATE TRIGGER immutable_content BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION resolv_immutable_content()'))
        # Anonymous intake may insert but never read another tenant or global rows.
        conn.execute(text("CREATE POLICY d2c_intake_public_insert ON intake_requests FOR INSERT WITH CHECK (tenant_id IS NULL AND coalesce(current_setting('app.tenant_id',true),'')='')"))

        conn.execute(text("""CREATE OR REPLACE FUNCTION resolv_document_integrity() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE matching integer;
        BEGIN
          IF TG_TABLE_NAME='knowledge_documents' THEN
           IF NEW.active_version_id IS NOT NULL THEN
            SELECT count(*) INTO matching FROM knowledge_versions v WHERE v.id=NEW.active_version_id AND v.document_id=NEW.id AND v.tenant_id=NEW.tenant_id;
            IF matching<>1 THEN RAISE EXCEPTION 'invalid active document version'; END IF;
           END IF;
          ELSIF TG_TABLE_NAME='knowledge_versions' THEN
            SELECT count(*) INTO matching FROM knowledge_documents d JOIN knowledge_snapshots s ON s.id=NEW.id WHERE d.id=NEW.document_id AND d.tenant_id=NEW.tenant_id AND s.tenant_id=NEW.tenant_id;
            IF matching<>1 THEN RAISE EXCEPTION 'invalid version parent'; END IF;
          END IF;
          RETURN NEW;
        END $$"""))
        for table in ('knowledge_documents','knowledge_versions'):
            conn.execute(text(f'CREATE CONSTRAINT TRIGGER document_integrity AFTER INSERT OR UPDATE ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION resolv_document_integrity()'))
