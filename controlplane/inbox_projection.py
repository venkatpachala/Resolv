"""Bounded, tenant-scoped related rows for an already authorized inbox page."""
from sqlalchemy import select,func
from db.models import OperatorCaseRow,MessageRow,WorkflowRunRow


def load_page_related(db,tenant,cases):
    if any(case.tenant_id!=tenant for case in cases):raise ValueError('Inbox page tenant mismatch')
    identities=[case.case_id for case in cases]
    if not identities:return {}
    owners={row.id:row for row in db.scalars(select(OperatorCaseRow).where(
        OperatorCaseRow.tenant_id==tenant,OperatorCaseRow.id.in_(identities)))}
    latest=select(func.max(MessageRow.id).label('message_id')).where(
        MessageRow.case_id.in_(identities)).group_by(MessageRow.case_id).subquery()
    messages={row.case_id:row for row in db.scalars(select(MessageRow).join(
        latest,latest.c.message_id==MessageRow.id))}
    ranked=select(WorkflowRunRow.id.label('run_id'),func.row_number().over(
        partition_by=WorkflowRunRow.case_id,
        order_by=(WorkflowRunRow.created_at.desc(),WorkflowRunRow.id.desc())).label('rank')).where(
        WorkflowRunRow.tenant_id==tenant,WorkflowRunRow.case_id.in_(identities)).subquery()
    runs={row.case_id:row for row in db.scalars(select(WorkflowRunRow).join(
        ranked,ranked.c.run_id==WorkflowRunRow.id).where(ranked.c.rank==1))}
    return {identity:(owners.get(identity),messages.get(identity),runs.get(identity))for identity in identities}
