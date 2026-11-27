import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from choreograph.codex_provider import EVENT_BYTES, CodexTransport, _run_child, _turn, codex_readiness
from choreograph.errors import DomainError

INTENT = {'intent': 'quote', 'service': 'deep', 'bedrooms': 2, 'oven': None, 'requested_date': None,
          'requested_time': None, 'guide_question': None, 'period': None}


def events(message=INTENT, *, startup=(), items=(), usage=None):
    emitted = [{'type': 'thread.started', 'thread_id': 'opaque-cli-reference'}, *startup,
               {'type': 'turn.started'}, *items,
               {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': json.dumps(message)}},
               {'type': 'turn.completed', 'usage': usage or {'input_tokens': 8000, 'output_tokens': 220}}]
    return '\n'.join(json.dumps(event) for event in emitted).encode()


class Meter:
    def __init__(self):
        self.grant = SimpleNamespace(response_model='gpt-6.1-terra')
        self.attempts = []
        self.monotonic_deadline = 30
        self.monotonic_clock = lambda: 5

    def run(self, phase, batch, *, input_tokens, output_tokens, invoke):
        result = invoke()
        assert 0 <= result.usage.input_tokens <= input_tokens
        assert 0 <= result.usage.output_tokens <= output_tokens
        self.attempts.append((phase, batch, result.usage, result.reference))
        return result.value


def test_codex_preserves_task_schemas_and_admission_without_api_client():
    calls = []
    meter = Meter()

    def runner(binary, args, payload, cwd, *, timeout, status=False):
        calls.append((Path(cwd), args, status, timeout))
        assert binary == 'official-local-cli'
        if status:
            assert args[-2:] == ['login', 'status'] and payload == b''
            return 0, b'Logged in using ChatGPT\n', b''
        assert args[-1] == '-' and '--ignore-user-config' in args and '--ignore-rules' in args and '--ephemeral' in args
        assert args[args.index('--sandbox')+1] == 'read-only'
        assert [*args].count('--disable') >= 10 and 'shell_tool' in args
        assert 'mcp_servers={}' in args and 'web_search="disabled"' in args
        assert 'forced_login_method="chatgpt"' in args
        assert 'model_providers.choreograph_subscription.request_max_retries=0' in args
        assert 'model_providers.choreograph_subscription.stream_max_retries=0' in args
        assert 'model_providers.choreograph_subscription.requires_openai_auth=true' in args
        assert json.loads(payload)['enquiry'] == 'Please deep clean my two bedrooms.'
        assert json.loads(payload)['context'] == {'history': ['Earlier turn']}
        schema_path = Path(args[args.index('--output-schema')+1])
        assert schema_path.parent == cwd
        schema = json.loads(schema_path.read_text('ascii'))
        assert not schema['additionalProperties'] and 'period' in schema['required']
        guidance = (cwd / 'instructions.md').read_text('utf-8')
        assert 'intent interpreter' in guidance and 'Earlier turn' not in guidance
        assert not any('bedrooms.' in arg for arg in args)
        return 0, events(items=[{'type': 'item.completed', 'item': {'type': 'error', 'message': 'nonfatal'}}]), b''

    binary = codex_readiness(resolve=lambda: 'official-local-cli', run=runner)
    transport = CodexTransport(model='gpt-6.1-terra', executable=binary, run=runner)
    scoped = transport.with_admission(meter).with_context({'history': ['Earlier turn']})
    intent = scoped.interpret('Please deep clean my two bedrooms.', {}, 'UTC', '2026-11-27')
    assert intent.intent == 'quote' and intent.bedrooms == 2
    assert not hasattr(scoped, 'client')
    assert [(call[2], call[3]) for call in calls] == [(True, 4), (True, 4), (False, 23)]
    assert meter.attempts[0][:2] == ('interpret', 0)
    assert meter.attempts[0][2].input_tokens == 8000
    assert meter.attempts[0][3] == 'opaque-cli-reference'
    assert all(not directory.exists() for directory, *_ in calls)


def test_api_key_auth_never_reaches_inference():
    calls = []

    def runner(binary, args, payload, cwd, *, timeout, status=False):
        calls.append(status)
        return 0, b'Logged in using an API key\n', b''

    transport = CodexTransport(model='gpt-6.1-terra', executable='local-cli', run=runner).with_admission(Meter())
    with pytest.raises(DomainError, match='CODEX_SIGN_IN'):
        transport.interpret('Hello', {}, 'UTC', '2026-11-27')
    assert calls == [True] and not transport.admission.attempts


def test_completed_startup_notice_preserves_final_result_and_usage():
    notice = {'type': 'item.completed', 'item': {'type': 'error', 'message': 'configuration notice'}}
    result = _turn(events(startup=[notice]))
    assert json.loads(result.value) == INTENT and result.usage.input_tokens == 8000
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _turn(json.dumps(notice).encode() + b'\n' + events())
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _turn(events(startup=[{'type': 'item.completed', 'item': {'type': 'command_execution'}}]))


@pytest.mark.parametrize('item', ['command_execution', 'file_change', 'mcp_tool_call', 'web_search'])
def test_tool_or_untrusted_protocol_cannot_return_success(item):
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _turn(events(items=[{'type': 'item.updated', 'item': {'type': item}}]))


def test_incomplete_malformed_and_quota_receipts_stay_safe():
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _turn(events().rsplit(b'\n', 1)[0])
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _turn(b'{}\n' * 1025)
    with pytest.raises(DomainError, match='CODEX_BUSY') as error:
        _turn(b'{"type":"turn.failed","error":{"message":"rate limit private-text"}}')
    assert 'private-text' not in error.value.message
    assert _turn(events(usage={'input_tokens': True, 'output_tokens': 10})).usage is None


def test_actual_child_blocks_keys_and_has_bounded_result(tmp_path, monkeypatch):
    for name in ('OPENAI_API_KEY', 'CODEX_API_KEY', 'OPENAI_BASE_URL', 'HTTPS_PROXY'):
        monkeypatch.setenv(name, 'synthetic-danger-sentinel')
    code, out, _ = _run_child(sys.executable, ['-c', 'import os,sys; '
        'assert not any(value == "synthetic-danger-sentinel" for value in os.environ.values()); '
        'print(sys.stdin.read())'], b'safe test', tmp_path, timeout=4)
    assert code == 0 and out.strip() == b'safe test'
    with pytest.raises(DomainError, match='ASSISTANT_FORMAT'):
        _run_child(sys.executable, ['-c', f'print("x" * {EVENT_BYTES})'], b'', tmp_path, timeout=4)
    with pytest.raises(DomainError, match='ASSISTANT_TIMEOUT'):
        _run_child(sys.executable, ['-c', 'import time; time.sleep(10)'], b'', tmp_path, timeout=.25)
