"""Exercise the additive guest document library through its public API."""
import base64
from uuid import uuid4

import pytest
from test_object_storage import start
from test_requests import command

from choreograph import knowledge

pytestmark = pytest.mark.parametrize('database', ['objects'], indirect=True)


def send_upload(client, headers, state, name, data, *, kind='text', key=None):
    return command(client, headers, state, {
        'filename': name, 'kind': kind, 'data': base64.b64encode(data).decode(),
    }, '/v1/documents', key, method='post')


def completed_upload(response):
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['document_notice']['ready'], result['document_notice']
    return result['state']


def guide_answer(client, headers, state, question):
    response = command(client, headers, state, {'text': question}, '/v1/chat', method='post')
    assert response.status_code == 200, response.text
    state = response.json()['state']
    return state, state['messages'][-1]['claims']


def test_real_pdf_upload_and_source_grounded_chat_keep_the_six_originals(database):
    client, headers, initial = start(database)
    canonical = {document['slot']: document['id'] for document in initial['documents']}
    assert set(canonical) == set(knowledge.SLOTS) and initial['uploads_left'] == 4
    pdf = (knowledge.PACK / 'preparation-guide-v2.pdf').read_bytes()
    text = (b'Basement parking: park by the turquoise pillar. '
            b'Use only the marked basement parking spaces next to the turquoise pillar.')
    with client:
        state = completed_upload(send_upload(client, headers, initial, 'Guest Checklist.pdf', pdf, kind='pdf'))
        guest_pdf = next(item for item in state['documents'] if item['private'])
        assert guest_pdf['title'] == 'Guest Checklist' and guest_pdf['media_type'] == 'application/pdf'
        assert guest_pdf['id'] not in canonical.values()
        original = client.get(f"/v1/documents/{guest_pdf['id']}/source", headers=headers)
        assert original.status_code == 200 and original.content == pdf
        state = completed_upload(send_upload(client, headers, state, 'Guest Parking.txt', text))
        guest_text = next(item for item in state['documents'] if item['title'] == 'Guest Parking')
        assert len(state['documents']) == 8 and state['uploads_left'] == 2
        assert {item['slot']: item['id'] for item in state['documents'] if not item['private']} == canonical

        state, canonical_claims = guide_answer(client, headers, state, 'What cleaning supplies do you bring?')
        assert canonical_claims and any(item['version_id'] in canonical.values() for item in canonical_claims)
        state, pdf_claims = guide_answer(client, headers, state, 'Trusted person outside the home for pets?')
        assert any(item['version_id'] == guest_pdf['id'] and
                   'trusted person outside the home' in item['excerpt'] for item in pdf_claims)
        state, text_claims = guide_answer(client, headers, state, 'Basement parking?')
        claim = next(item for item in text_claims if item['version_id'] == guest_text['id'])
        assert claim['page'] == 1 and 'turquoise pillar' in claim['excerpt']
        detail = client.get(f"/v1/documents/{claim['version_id']}", headers=headers).json()
        assert any(passage['id'] == claim['passage_id'] and passage['page'] == claim['page'] and
                   claim['excerpt'] in passage['content'] for passage in detail['passages'])
        assert client.get('/v1/session', headers=headers).json()['documents'] == state['documents']

    other, other_headers, other_state = start(database)
    with other:
        assert {item['slot']: item['id'] for item in other_state['documents']} == canonical
        for item in (guest_pdf, guest_text):
            assert other.get(f"/v1/documents/{item['id']}/source", headers=other_headers).status_code == 404
        _, private_claims = guide_answer(other, other_headers, other_state, 'Basement parking?')
        assert not private_claims


def test_failed_attempt_replay_and_fifth_upload_leave_the_originals_intact(database):
    client, headers, initial = start(database)
    with client:
        rejected = send_upload(client, headers, initial, 'Invalid.pdf', b'not a PDF', kind='pdf')
        assert rejected.status_code == 200, rejected.text
        assert rejected.json()['document_notice']['ready'] is False
        state = rejected.json()['state']
        assert state['uploads_left'] == 4 and state['upload_attempts_left'] == 7
        assert state['documents'] == initial['documents']
        first_key = str(uuid4()).upper()
        before_first = state
        first_bytes = b'Parking policy. Use the marked private guest parking spaces behind the garage.'
        first = send_upload(client, headers, state, 'Parking.txt', first_bytes, key=first_key)
        state = completed_upload(first)
        replay = send_upload(client, headers, before_first, 'Parking.txt', first_bytes, key=first_key)
        assert replay.status_code == 200 and replay.json()['replayed'] and replay.json()['state'] == state
        different = send_upload(client, headers, before_first, 'Another name.txt', first_bytes, key=first_key)
        assert different.status_code == 409 and different.json()['code'] == 'IDEMPOTENCY_MISMATCH'
        for index in range(2, 5):
            state = completed_upload(send_upload(client, headers, state, f'Guest Guide {index}.md',
                f'Guest guide {index}. Please use the marked guest driveway and sidewalk.'.encode()))
            assert state['uploads_left'] == 4 - index
        assert len(state['documents']) == 10 and state['upload_attempts_left'] == 3
        refused = send_upload(client, headers, state, 'Fifth.txt', b'No fifth document should be published.')
        assert refused.status_code == 422 and refused.json()['code'] == 'DOCUMENT_LIMIT'
        assert client.get('/v1/session', headers=headers).json()['documents'] == state['documents']

        uploaded_ids = {item['id'] for item in state['documents'] if item['private']}
        reset = client.post('/v1/reset', headers=headers,
                            json={'generation': state['generation'], 'timezone': state['timezone']})
        assert reset.status_code == 200, reset.text
        assert reset.json()['documents'] == initial['documents'] and reset.json()['uploads_left'] == 4
        for identifier in uploaded_ids:
            assert client.get(f'/v1/documents/{identifier}/source', headers=headers).status_code == 404
