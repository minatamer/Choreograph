def main(*,prepare_codex_knowledge=False):
    from os import environ

    import uvicorn

    from .api import create_app
    from .composition import compose_ai
    from .crm_composition import compose_crm
    from .db import build_engine
    from .mcp.configuration import configuration as mcp_configuration
    from .settings import load_local
    settings = load_local()
    engine = build_engine(settings)
    runtime = None
    crm_runtime = None
    try:
        if prepare_codex_knowledge:
            from datetime import UTC, datetime

            from .knowledge import prepare_pack
            from .local_embedding import LocalEmbedding
            from .tokenizers import load_tokenizer
            if not settings.live_ai or settings.live_ai.provider!='codex':
                raise ValueError('CODEX_LOCAL_CONFIGURATION_REQUIRED')
            spec=settings.live_ai.spec
            result=prepare_pack(engine,datetime.now(UTC),spec=spec,embedder=LocalEmbedding(),
                                tokenizer=load_tokenizer(spec.tokenizer))
            print(f'{{"code":"CODEX_KNOWLEDGE_PREPARED","count":{result["prepared"]}}}',flush=True)
            return
        runtime = compose_ai(settings, engine)
        crm_runtime = compose_crm(settings,engine)
        mcp_config = mcp_configuration(environ, settings.origin, local=True)
        app = create_app(settings, engine, ai_runtime=runtime, crm_provider=crm_runtime, mcp_config=mcp_config)
        uvicorn.run(app, host="127.0.0.1", port=45861, access_log=False, log_level="critical")
    finally:
        try:
            try:
                if crm_runtime is not None:crm_runtime.close()
            finally:
                if runtime is not None:runtime.close()
        finally:
            engine.dispose()


if __name__ == "__main__":
    import argparse

    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare-codex-knowledge',action='store_true')
    main(prepare_codex_knowledge=parser.parse_args().prepare_codex_knowledge)
