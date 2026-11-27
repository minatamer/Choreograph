"""The local Codex retrieval path uses actual, scoped document passages."""

import base64
import json
import math
from datetime import UTC, datetime

import pytest

from choreograph import knowledge
from choreograph.ai_admission import FAKE_SPEC
from choreograph.errors import DomainError
from choreograph.local_embedding import CODEX_EMBEDDING_SPEC, LocalEmbedding
from choreograph.models import Workspace
from choreograph.object_store import FileObjects, ObjectEngine
from choreograph.persistence import Session
from choreograph.sessions import create_workspace
from choreograph.tokenizers import load_tokenizer

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


def test_local_vectors_are_normalized_repeatable_and_bounded():
    embedder = LocalEmbedding()
    assert embedder.spec.profile_id != FAKE_SPEC.profile_id
    vectors = embedder.get_text_embedding_batch(['Cats wait outside', 'أين غرفة القطط؟', '?'])
    assert vectors[0] == embedder.get_query_embedding('pets wait outside')
    assert vectors[1] == LocalEmbedding().get_query_embedding('أين غرفة القطط؟')
    assert vectors[2] != vectors[1]
    for vector in vectors:
        assert len(vector) == CODEX_EMBEDDING_SPEC.dimensions
        assert math.sqrt(sum(value * value for value in vector)) == pytest.approx(1.0)
    for invalid_batch in (['valid', ' '], ['valid'] * 65, ['a' * 6001]):
        with pytest.raises(DomainError, match='EMBEDDING_INPUT'):
            embedder.get_text_embedding_batch(invalid_batch)


def test_local_pack_retrieves_authored_answers_and_private_replacement(tmp_path):
    key = base64.urlsafe_b64encode(bytes(32)).decode()
    engine = ObjectEngine(FileObjects(tmp_path / 'private'), key)
    embedder = LocalEmbedding()
    spec = embedder.spec
    tokenizer = load_tokenizer(spec.tokenizer)
    prepared = {'spec': spec, 'embedder': embedder, 'tokenizer': tokenizer}
    try:
        assert knowledge.prepare_pack(engine, NOW, **prepared) == {'prepared': 6}
        assert knowledge.prepare_pack(engine, NOW, **prepared) == {'prepared': 0}
        with Session(engine) as db, db.begin():
            owner, _ = create_workspace(db, 'UTC', NOW, embedding_profile_id=spec.profile_id)
            other, _ = create_workspace(db, 'UTC', NOW, embedding_profile_id=spec.profile_id)
            knowledge.attach_samples(db, owner)
            knowledge.attach_samples(db, other)
            owner_id, other_id = owner.id, other.id
        evaluation = json.loads((knowledge.PACK / 'evaluation.json').read_text(encoding='utf-8'))
        assert {row['slot'] for row in evaluation} == set(knowledge.SLOTS)
        with Session(engine) as db:
            owner = db.get(Workspace, owner_id)
            for row in evaluation:
                hits = knowledge.retrieve(db, owner, row['question'],
                    vector=knowledge.query_embedding(embedder, row['question']), spec=spec)
                assert any(hit.node.metadata['slot'] == row['slot'] and hit.node.metadata['page'] == row['page']
                           and row['contains'] in hit.node.text for hit in hits), row['question']
            original = knowledge.authorized_slot(db, owner, 'preparation').id
        data = (knowledge.PACK / 'preparation-guide-v2.pdf').read_bytes()
        replacement = knowledge.parse_version(data, 'pdf', 'preparation', 'Preparation Guide', 'Guest 1', NOW,
            owner=owner_id, spec=spec, tokenizer=tokenizer)
        built = knowledge.embed_version(replacement, embedder)
        with Session(engine) as db, db.begin():
            owner = db.get(Workspace, owner_id)
            assert knowledge.publish_replacement(db, owner, replacement, built, original, owner.revision, NOW)['ready']
        question = 'What should I do with my cats during the appointment?'
        vector = knowledge.query_embedding(embedder, question)
        with Session(engine) as db:
            owner = db.get(Workspace, owner_id)
            other = db.get(Workspace, other_id)
            owner_hits = knowledge.retrieve(db, owner, question, vector=vector, spec=spec)
            other_hits = knowledge.retrieve(db, other, question, vector=vector, spec=spec)
            assert any('trusted person outside the home' in hit.node.text for hit in owner_hits)
            assert any('separate safe room' in hit.node.text for hit in other_hits)
            assert all(hit.node.metadata['version_id'] != str(built[0].id) for hit in other_hits)
            assert knowledge.source(db, owner, built[0].id).source == data
            with pytest.raises(DomainError, match='SOURCE_UNAVAILABLE'):
                knowledge.source(db, other, built[0].id)
    finally:
        engine.dispose()
