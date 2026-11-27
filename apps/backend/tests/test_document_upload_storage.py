from datetime import UTC, datetime

import pytest

from choreograph import knowledge
from choreograph.ai_admission import FAKE_SPEC, EmbeddingSpec
from choreograph.errors import DomainError
from choreograph.guest_pdf_files import GuestPDFFile
from choreograph.models import Chunk, DocumentVersion, Manifest, Workspace
from choreograph.persistence import Session, is_object, repo_values
from choreograph.sessions import create_workspace

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


def test_upload_names_preserve_file_stems_and_reject_ambiguous_input():
    assert knowledge.upload_title('  Cafe\u0301 - Team_Guide.PDF', 'pdf') == 'Café - Team_Guide'
    assert knowledge.upload_title('Household FAQ.md', 'text') == 'Household FAQ'
    for filename in ('/private/Guide.pdf', 'C:\\private\\Guide.pdf', '\u202eGuide.pdf', '.pdf', '....pdf'):
        with pytest.raises(DomainError, match='DOCUMENT_NAME'):
            knowledge.upload_title(filename, 'pdf')
    with pytest.raises(DomainError, match='DOCUMENT_FORMAT'):
        knowledge.upload_title('Renamed Guide.txt', 'pdf')


@pytest.mark.parametrize('database', ['postgres', 'objects'], indirect=True)
def test_legacy_replacement_becomes_a_private_upload_and_preserves_pdf_citations(database):
    engine, _ = database
    new_bytes = (knowledge.PACK / 'preparation-guide-v2.pdf').read_bytes()
    with Session(engine) as db, db.begin():
        if not is_object(db):
            knowledge.prepare_samples(db, NOW)
        owner, _ = create_workspace(db, 'UTC', NOW)
        other, _ = create_workspace(db, 'UTC', NOW)
        knowledge.attach_samples(db, owner)
        knowledge.attach_samples(db, other)
        original = db.get(Manifest, (owner.id, 'preparation')).version_id
        assert knowledge.replace(db, owner, 'preparation', new_bytes, 'pdf', NOW)['ready']
        legacy = db.get(Manifest, (owner.id, 'preparation')).version_id
        chunks = repo_values(db, Chunk, 'id', filters={'version_id': legacy})
        owner_id, other_id = owner.id, other.id
        assert knowledge.uploads_left(db, owner) == 3
        key = db.get(GuestPDFFile, legacy).object_key if is_object(db) else None

    with Session(engine) as db, db.begin():
        owner = db.get(Workspace, owner_id)
        knowledge.attach_samples(db, owner)
        knowledge.attach_samples(db, owner)
        assert db.get(Manifest, (owner.id, 'preparation')).version_id == original
        assert db.get(Manifest, (owner.id, f'guest-{legacy}')).version_id == legacy
        assert knowledge.uploads_left(db, owner) == 3
        documents = knowledge.documents(db, owner)
        assert len(documents) == 7
        assert all(not document['private'] for document in documents[:6])
        assert documents[-1]['id'] == legacy and documents[-1]['private']

    with Session(engine) as db:
        owner = db.get(Workspace, owner_id)
        other = db.get(Workspace, other_id)
        assert knowledge.source(db, owner, legacy).source == new_bytes
        assert knowledge.source(db, owner, original).source == (knowledge.PACK / 'preparation-guide.pdf').read_bytes()
        assert set(repo_values(db, Chunk, 'id', filters={'version_id': legacy})) == set(chunks)
        assert db.get(DocumentVersion, legacy).slot == f'guest-{legacy}'
        if key is not None:
            assert db.get(GuestPDFFile, legacy).object_key == key
        with pytest.raises(DomainError, match='SOURCE_UNAVAILABLE'):
            knowledge.source(db, other, legacy)


@pytest.mark.parametrize('database', ['objects'], indirect=True)
def test_legacy_slot_change_requires_both_manifest_entries(database):
    engine, _ = database
    with Session(engine) as db, db.begin():
        owner, _ = create_workspace(db, 'UTC', NOW)
        knowledge.attach_samples(db, owner)
        assert knowledge.replace(db, owner, 'preparation', b'This is the private prep note.', 'text', NOW)['ready']
        version_id = db.get(Manifest, (owner.id, 'preparation')).version_id

    with pytest.raises(ValueError, match='DOCUMENT_IDENTITY_IMMUTABLE'), Session(engine) as db, db.begin():
        db.get(DocumentVersion, version_id).slot = f'guest-{version_id}'


@pytest.mark.parametrize('database', ['objects'], indirect=True)
def test_mixed_legacy_fake_profile_reattaches_compatible_canonical_sources(database):
    engine, _ = database
    mixed = EmbeddingSpec('fake', 'legacy-mixed-fake64', 64, 'llama-token-page-v1', 'whitespace-v1')
    old_text = b'This is the saved pet preparation note from the legacy workspace.'
    with Session(engine) as db, db.begin():
        knowledge.register_profile(db, mixed)
        owner, _ = create_workspace(db, 'UTC', NOW, embedding_profile_id=mixed.profile_id)
        old, chunks = knowledge.build_version(old_text, 'text', 'preparation', 'Saved guide', '1', NOW, owner=owner.id)
        db.add(old)
        db.add_all(chunks)
        db.add(Manifest(workspace_id=owner.id, slot='preparation', version_id=old.id))
        owner_id, old_id = owner.id, old.id

    with Session(engine) as db, db.begin():
        owner = db.get(Workspace, owner_id)
        knowledge.attach_samples(db, owner)
        documents = knowledge.documents(db, owner)
        assert len(documents) == 7
        assert {document['slot'] for document in documents if not document['private']} == set(knowledge.SLOTS)
        for document in documents[:6]:
            assert db.get(DocumentVersion, document['id']).embedding_profile_id == FAKE_SPEC.profile_id
        assert db.get(Manifest, (owner.id, f'guest-{old_id}')).version_id == old_id
        assert knowledge.source(db, owner, old_id).source == old_text
        hits = knowledge.retrieve(db, owner, 'pets preparation safe room')
        assert any('separate safe room' in hit.node.text for hit in hits)


@pytest.mark.parametrize('database', ['objects'], indirect=True)
def test_legacy_rekey_does_not_repeat_from_a_stale_manifest(database):
    engine, _ = database
    with Session(engine) as db, db.begin():
        owner, _ = create_workspace(db, 'UTC', NOW)
        knowledge.attach_samples(db, owner)
        assert knowledge.replace(db, owner, 'preparation', b'This is the old private prep note.', 'text', NOW)['ready']
        owner_id = owner.id

    with Session(engine) as stale:
        owner = stale.get(Workspace, owner_id)
        old = stale.get(Manifest, (owner_id, 'preparation')).version_id
        with Session(engine) as fresh, fresh.begin():
            knowledge.attach_samples(fresh, fresh.get(Workspace, owner_id))
        with pytest.raises(DomainError, match='WRITE_RETRY'), stale.begin():
            knowledge.attach_samples(stale, owner)

    with Session(engine) as db, db.begin():
        owner = db.get(Workspace, owner_id)
        knowledge.attach_samples(db, owner)
        assert len(knowledge.documents(db, owner)) == 7
        assert db.get(Manifest, (owner_id, f'guest-{old}')).version_id == old
