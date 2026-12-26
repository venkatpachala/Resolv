"""V3 document lifecycle; restore/replace require the last read revision."""
from fastapi import APIRouter, Request, HTTPException, UploadFile, File, Form
from gateway.routers.desk import staff
from gateway.contracts import VersionEdit, VersionRestore, VersionedDocument
from controlplane.knowledge_versions import document, view, restore, VersionConflict, deactivate
from db.session import SessionLocal

router = APIRouter(tags=['knowledge-versions'])


def translated(fn):
    try:
        return fn()
    except LookupError:
        raise HTTPException(404, 'document not found')
    except VersionConflict as exc:
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError:
        raise HTTPException(400, 'Policy ingestion failed; active policy unchanged')


@router.get('/v1/knowledge/{document_id}/versions', response_model=VersionedDocument)
def versions(document_id: str, request: Request):
    principal = staff(request)
    def read():
        with SessionLocal() as db:
            return view(db, document(db, principal.tenant_id, document_id))
    return translated(read)


@router.get('/v1/knowledge/{document_id}/active', response_model=VersionedDocument)
def active(document_id: str, request: Request):
    return versions(document_id, request)


@router.put('/v1/knowledge/{document_id}/text', response_model=VersionedDocument)
def replace_text(document_id: str, body: VersionEdit, request: Request):
    principal = staff(request)
    from controlplane.knowledge import store_text
    def replace():
        with SessionLocal() as db:
            document(db, principal.tenant_id, document_id)
        store_text(principal.tenant_id, body.title, body.category, body.text,
            document_id=document_id, expected_revision=body.expected_revision)
        return versions(document_id, request)
    return translated(replace)


@router.put('/v1/knowledge/{document_id}/pdf', response_model=VersionedDocument)
async def replace_pdf(document_id: str, request: Request, file: UploadFile = File(...), expected_revision: int = Form(..., ge=1)):
    principal = staff(request)
    from controlplane.knowledge import store_pdf, MAX_PDF_BYTES
    with SessionLocal() as db:
        translated(lambda: document(db, principal.tenant_id, document_id))
    data = await file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, 'PDF exceeds upload limit')
    from starlette.concurrency import run_in_threadpool
    await run_in_threadpool(lambda: translated(lambda: store_pdf(principal.tenant_id,
        file.filename or 'policy.pdf', data, document_id=document_id, expected_revision=expected_revision)))
    return versions(document_id, request)


@router.post('/v1/knowledge/{document_id}/restore', response_model=VersionedDocument)
def restore_version(document_id: str, body: VersionRestore, request: Request):
    principal = staff(request)
    return translated(lambda: restore(principal.tenant_id, document_id, body.version_id, body.expected_revision))
