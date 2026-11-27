"""Object-mode lifecycle for encrypted guest originals."""
import hashlib
import logging
from contextlib import suppress
from datetime import datetime, timedelta
from uuid import UUID

from cryptography.fernet import InvalidToken
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .errors import DomainError
from .parse_document import MAX_PDF_BYTES
from .persistence import Session, is_object, repo_rows, storage_retry

logger=logging.getLogger(__name__)


class ObjectOnlyBase(DeclarativeBase):
    """Lifecycle records live in the object shard and need no SQL table."""


class GuestPDFFile(ObjectOnlyBase):
    __tablename__ = 'guest_pdf_files'
    id: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID]
    generation: Mapped[int]
    delete_after: Mapped[datetime | None]
    purging: Mapped[bool]

    @property
    def object_key(self):
        return pdf_key(self.workspace_id, self.generation, self.id)


def pdf_key(workspace_id, generation, version_id):
    return f'guest-pdfs/{workspace_id}/{generation}/{version_id}'


def external_pdf(document):
    return document.owner_id is not None and document.media_type == 'application/pdf' and document.source == b''


@storage_retry
def _register(engine, document, now):
    with Session(engine) as db, db.begin():
        db.add(GuestPDFFile(id=document.id, workspace_id=document.owner_id, generation=document.generation,
                            delete_after=now+timedelta(minutes=5), purging=False))


def store(db, document, now):
    if (not document.source or len(document.source)>MAX_PDF_BYTES or
            hashlib.sha256(document.source).hexdigest()!=document.sha256):
        raise ValueError('STORAGE_SOURCE_INVALID')
    db.hold_lease('workspace-'+str(document.owner_id))
    _register(db.engine, document, now)
    name=pdf_key(document.owner_id, document.generation, document.id)
    # Once a collector starts deleting the reservation, a delayed uploader
    # cannot recreate the original with a stale generation precondition.
    generation=db.engine.objects.replace(name, b'', '0')
    try:
        db.rebase(*db.engine.load())
        file=db.get(GuestPDFFile, document.id)
        if file is None or file.purging:
            raise DomainError('DOCUMENT_CHANGED','The document changed. Refresh before continuing.',409)
    except (DomainError, ValueError, OSError):
        # A suspended writer may have created an empty reservation after its
        # marker was collected. Remove only the empty generation we acquired.
        with suppress(DomainError,OSError):db.engine.objects.delete(name,generation)
        raise
    db.engine.objects.replace(name, db.engine.cipher.encrypt(document.source), generation)
    document.source=b''
    file.delete_after=None


def original(db, document):
    name=pdf_key(document.owner_id, document.generation, document.id)
    try:
        blob,_=db.engine.objects.read(name)
        if not blob:
            raise DomainError('SOURCE_UNAVAILABLE','This source is no longer available in this demo.',404)
        # Fernet encoding and overhead fit within two times the plaintext bound.
        if len(blob)>2*MAX_PDF_BYTES:raise ValueError('STORAGE_SIZE_INVALID')
        source=db.engine.cipher.decrypt(blob)
        if not source or len(source)>MAX_PDF_BYTES or hashlib.sha256(source).hexdigest()!=document.sha256:
            raise ValueError('STORAGE_SOURCE_INVALID')
        return source
    except (InvalidToken, ValueError, OSError):
        raise DomainError('STORAGE_UNAVAILABLE','Private storage is unavailable. Please try again shortly.',503) from None


def retire(db, document, now):
    if external_pdf(document):
        file=db.get(GuestPDFFile, document.id)
        file.delete_after=now


@storage_retry
def _claim_deletion(engine, candidate, now):
    from .models import DocumentVersion

    with Session(engine) as db, db.begin():
        if not db.hold_lease('workspace-'+str(candidate.workspace_id),wait=False):return None
        file=db.get(GuestPDFFile,candidate.id)
        if file is None or file.delete_after is None or file.delete_after>now:return None
        if db.get(DocumentVersion,file.id) is not None:return None
        # Fence publication durably before touching the original. This record
        # also survives an unknown deletion result or a process interruption.
        file.purging=True
        file.delete_after=now+timedelta(minutes=1)
        return file.object_key


@storage_retry
def _ack_deletion(engine, file_id):
    with Session(engine) as db, db.begin():
        file=db.get(GuestPDFFile,file_id)
        if file is not None and file.purging:db.delete(file)


def sweep(engine, now):
    if not is_object(engine):return
    with Session(engine) as db:
        files=repo_rows(db,GuestPDFFile,predicate=lambda file:file.delete_after is not None and file.delete_after<=now,
                        order=lambda file:file.delete_after,limit=2)
    for file in files:
        try:
            name=_claim_deletion(engine,file,now)
            if name is None:continue
            engine.objects.delete(name)
            _ack_deletion(engine,file.id)
        except (DomainError, OSError):
            # An uncleared lifecycle record is retried by the next due sweep.
            logger.warning('GUEST_PDF_CLEANUP_RETRY')
