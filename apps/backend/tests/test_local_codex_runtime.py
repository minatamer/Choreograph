from dataclasses import replace
from uuid import uuid4

import pytest
from test_settings import values

from choreograph import codex_provider, composition
from choreograph.ai_admission import AttemptScope
from choreograph.local_embedding import CODEX_EMBEDDING_SPEC, LocalEmbedding
from choreograph.readiness import report
from choreograph.settings import Settings, load_environment


def local_values():
    return {**values(), 'DATABASE_ENABLED':'false', 'FAKE_MODE':'false', 'PAID_DEMO_ENABLED':'true',
            'AI_PROVIDER':'codex', 'CHOREOGRAPH_ORIGIN':'http://localhost:45860',
            'TURNSTILE_SITE_KEY':'synthetic-site', 'TURNSTILE_SECRET_KEY':'synthetic-secret'}


@pytest.mark.parametrize(('changes','code'), [
    ({'AI_PROVIDER':'unexpected'}, 'AI_PROVIDER_INVALID'),
    ({'DATABASE_ENABLED':'true'}, 'CODEX_LOCAL_OBJECTS_REQUIRED'),
    ({'TURNSTILE_SITE_KEY':'', 'TURNSTILE_SECRET_KEY':''}, 'TURNSTILE_CONFIGURATION_REQUIRED'),
    ({'CHOREOGRAPH_ORIGIN':'https://trychoreograph.com'}, 'CODEX_LOCAL_ONLY'),
    ({'PAID_DEMO_ENABLED':'false'}, 'LIVE_AI_NOT_ENABLED'),
])
def test_codex_rejects_invalid_local_targets(changes, code):
    with pytest.raises(ValueError,match=code):
        Settings.parse({**local_values(),**changes},local_codex_allowed=True)


def test_container_cannot_use_local_codex():
    with pytest.raises(ValueError,match='CODEX_LOCAL_ONLY'):
        load_environment(local_values())


def test_codex_composes_without_an_api_client_or_api_billing(monkeypatch):
    def unexpected_client(*args,**kwargs):
        pytest.fail('Codex mode must not construct an OpenAI API client')
    monkeypatch.setattr(composition,'_client',unexpected_client)
    monkeypatch.setattr(codex_provider,'codex_readiness',lambda:'test-cli')
    settings=Settings.parse(local_values(),local_codex_allowed=True)
    assert settings.profile=='live' and settings.live_ai.api_key is None
    with pytest.raises(ValueError,match='CODEX_LOCAL_ONLY'):
        composition.compose_ai(replace(settings,object_backend='gcs'),object())
    runtime=composition.compose_ai(settings,object())
    try:
        scoped=runtime.for_scope(AttemptScope(uuid4(),1,str(uuid4())))
        assert isinstance(scoped.assistant,codex_provider.CodexTransport)
        assert isinstance(scoped.embedder,LocalEmbedding) and scoped.spec==CODEX_EMBEDDING_SPEC
        assert scoped.admission.grant.policy=='local_codex_subscription'
        assert scoped.admission.grant.response_input_rate==scoped.admission.grant.response_output_rate==0
        assert scoped.admission.grant.embedding_input_rate==0
    finally:
        runtime.close()
    diagnostic=report(local_values(),local_codex_allowed=True)
    assert diagnostic['configuration']['ai_provider']=='codex'
    assert not diagnostic['missing'] and diagnostic['provider_calls']==0
