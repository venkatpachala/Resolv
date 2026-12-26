"""Trusted provenance scopes plus persisted-parent inheritance; unknown origin fails closed."""
from contextlib import contextmanager
from contextvars import ContextVar
from sqlalchemy import inspect, select

_current = ContextVar('conversation_provenance', default=None)


def current():
    return _current.get() or 'LEGACY'


@contextmanager
def provenance_scope(value):
    if value not in {'LIVE', 'TEST', 'LEGACY'}:
        raise ValueError('Invalid provenance')
    token = _current.set(value)
    try:
        yield
    finally:
        _current.reset(token)


def test_conversation():
    return provenance_scope('TEST')


def assign_provenance(session, flush_context, instances):
    from db.models import (CustomerSessionRow, SessionRow, CaseRow, MessageRow,
        InteractionRow, WorkflowRunRow, OutboxRow, KnowledgeVersionRow, KnowledgeContentRow)
    classes = (CustomerSessionRow, SessionRow, CaseRow, MessageRow, InteractionRow, WorkflowRunRow, OutboxRow)
    def parent(cls, key):
        if not key:
            return None
        return next((r for r in session.new if isinstance(r, cls) and inspect(r).mapper.primary_key_from_instance(r)[0] == key), None) or session.get(cls, key)
    def resolve(row, visiting=None):
        visiting = visiting or set()
        if id(row) in visiting:
            raise ValueError('Cyclic provenance parents')
        visiting.add(id(row))
        ancestor = None
        if isinstance(row, (CaseRow, MessageRow)):
            ancestor = parent(SessionRow, row.session_id)
        elif isinstance(row, (InteractionRow, WorkflowRunRow)) and row.case_id:
            ancestor = parent(CaseRow, row.case_id)
        elif isinstance(row, OutboxRow):
            payload = row.payload_json or {}
            ancestor = parent(WorkflowRunRow, payload.get('run_id')) or parent(CaseRow, payload.get('case_id'))
        elif isinstance(row, SessionRow):
            ancestor = session.execute(select(CustomerSessionRow).where(CustomerSessionRow.tenant_id == row.tenant_id,
                CustomerSessionRow.customer_ref == row.customer_id).order_by(CustomerSessionRow.created_at.desc()).limit(1)).scalar_one_or_none()
        if ancestor is not None:
            tenant = getattr(row, 'tenant_id', getattr(ancestor, 'tenant_id', None))
            if tenant != getattr(ancestor, 'tenant_id', tenant):
                raise ValueError('Cross-tenant parent association')
            if isinstance(row, MessageRow) and row.case_id:
                case = parent(CaseRow, row.case_id)
                if case is not None and case.session_id != row.session_id:
                    raise ValueError('Message case does not match session')
            if isinstance(row, CaseRow) and row.customer_id != ancestor.customer_id:
                raise ValueError('Case customer does not match session')
            value = resolve(ancestor, visiting) if ancestor in session.new else ancestor.provenance
            if _current.get() == 'TEST' and value != 'TEST':
                raise ValueError('TEST request cannot mutate LIVE or LEGACY parent')
            return value
        return current()
    for row in session.dirty:
        if isinstance(row, classes) and inspect(row).attrs.provenance.history.has_changes():
            raise ValueError('Provenance is immutable')
        if isinstance(row, (KnowledgeVersionRow, KnowledgeContentRow)) and session.is_modified(row, include_collections=True):
            raise ValueError('Knowledge version content is immutable')
    for row in list(session.new):
        if isinstance(row, classes):
            row.provenance = resolve(row)
