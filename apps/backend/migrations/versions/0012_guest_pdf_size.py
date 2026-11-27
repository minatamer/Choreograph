"""Allow larger guest PDF source rows in optional SQL mode."""
from alembic import op

revision = '0012'
down_revision = '0011'

SOURCE_CHECK = 'document_versions_source_check'


def upgrade():
    op.drop_constraint(SOURCE_CHECK, 'document_versions', type_='check')
    op.create_check_constraint(
        SOURCE_CHECK,
        'document_versions',
        "octet_length(source) <= CASE WHEN owner_id IS NOT NULL AND media_type = 'application/pdf' "
        'THEN 5242880 ELSE 2097152 END',
    )


def downgrade():
    # PostgreSQL validates existing rows before installing this constraint.
    op.drop_constraint(SOURCE_CHECK, 'document_versions', type_='check')
    op.create_check_constraint(SOURCE_CHECK, 'document_versions', 'octet_length(source) <= 2097152')
