"""Keep canonical documents beside bounded guest uploads in optional SQL mode."""
from alembic import op

revision = '0013'
down_revision = '0012'

ATTEMPT_CHECK = 'workspaces_ingestion_attempts_check'


def _attempt_limit(limit):
    op.drop_constraint(ATTEMPT_CHECK, 'workspaces', type_='check')
    op.create_check_constraint(ATTEMPT_CHECK, 'workspaces', f'ingestion_attempts BETWEEN 0 AND {limit}')


def _document_identity(slot_immutable):
    op.execute(f'''CREATE OR REPLACE FUNCTION guard_document_identity() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.owner_id IS DISTINCT FROM OLD.owner_id OR ({slot_immutable})
        OR NEW.embedding_profile_id<>OLD.embedding_profile_id OR NEW.embedding_model<>OLD.embedding_model
        OR NEW.chunker_version<>OLD.chunker_version
        OR (OLD.state='ready' AND (NEW.source IS DISTINCT FROM OLD.source OR NEW.sha256<>OLD.sha256
            OR NEW.title<>OLD.title OR NEW.version<>OLD.version OR NEW.media_type<>OLD.media_type
            OR NEW.page_count<>OLD.page_count OR NEW.generation<>OLD.generation))
        OR (NEW.state<>'ready' AND EXISTS(SELECT 1 FROM document_manifest WHERE version_id=OLD.id)) THEN
        RAISE EXCEPTION 'DOCUMENT_IDENTITY_IMMUTABLE' USING ERRCODE='23514'; END IF; RETURN NEW; END $$;
    ''')


def upgrade():
    _attempt_limit(8)
    # The old manifest slot must already point back to the canonical original.
    # Every private version field except the one-way slot rename stays immutable.
    _document_identity('''NEW.slot<>OLD.slot AND NOT (
        OLD.owner_id IS NOT NULL AND OLD.state='ready' AND NEW.state='ready'
        AND OLD.slot IN ('service','preparation','access','changes','safety','questions')
        AND NEW.slot='guest-' || OLD.id::text
        AND NOT EXISTS(SELECT 1 FROM document_manifest WHERE version_id=OLD.id)
        AND EXISTS(SELECT 1 FROM document_manifest m
            JOIN document_versions canonical ON canonical.id=m.version_id
            JOIN workspaces w ON w.id=m.workspace_id
            WHERE m.workspace_id=OLD.owner_id AND m.slot=OLD.slot
            AND w.active AND w.generation=OLD.generation
            AND canonical.owner_id IS NULL AND canonical.slot=OLD.slot AND canonical.state='ready')
    )''')


def downgrade():
    op.execute('''DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM document_manifest WHERE slot LIKE 'guest-%') THEN
        RAISE EXCEPTION 'GUEST_DOCUMENT_DOWNGRADE_FORBIDDEN';
      END IF;
    END $$;''')
    _attempt_limit(3)
    _document_identity('NEW.slot<>OLD.slot')
