from uuid import uuid4

from fastapi import APIRouter, UploadFile
from starlette.concurrency import run_in_threadpool

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.errors import ErrorOut
from study_tutor.api.models import DocumentOut
from study_tutor.documents.chunking import split_text
from study_tutor.documents.parsing import extract_text, safe_filename
from study_tutor.errors import NotFoundError, PayloadTooLargeError
from study_tutor.metrics import track

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post(
    "",
    status_code=201,
    response_model=DocumentOut,
    operation_id="uploadDocument",
    responses={413: {"model": ErrorOut}},
)
async def upload_document(file: UploadFile, learner: CurrentLearner, services: ServicesDep) -> DocumentOut:
    limit_mb = services.settings.max_upload_mb
    data = await file.read(limit_mb * 1024 * 1024 + 1)
    if len(data) > limit_mb * 1024 * 1024:
        raise PayloadTooLargeError(f"Files must be {limit_mb} MB or smaller.")
    filename = safe_filename(file.filename)
    text = await run_in_threadpool(extract_text, filename, data)
    chunks = split_text(text)
    document_id = uuid4().hex
    async with track("upload_document", learner_id=learner.id, document_id=document_id):
        await services.materials.add(learner.id, document_id, filename, chunks)
    try:
        record = await services.documents.create(learner.id, document_id, filename, len(data), len(chunks))
    except Exception:
        await services.materials.delete_document(learner.id, document_id)
        raise
    return DocumentOut.from_record(record)


@router.get("", response_model=list[DocumentOut], operation_id="listDocuments")
async def list_documents(learner: CurrentLearner, services: ServicesDep) -> list[DocumentOut]:
    return [DocumentOut.from_record(record) for record in await services.documents.list(learner.id)]


@router.delete("/{document_id}", status_code=204, operation_id="deleteDocument")
async def delete_document(document_id: str, learner: CurrentLearner, services: ServicesDep) -> None:
    if await services.documents.get(learner.id, document_id) is None:
        raise NotFoundError("Document not found.")
    await services.materials.delete_document(learner.id, document_id)
    await services.documents.delete(learner.id, document_id)
