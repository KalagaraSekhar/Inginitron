"""Add cached embeddings to engineering memories."""
from alembic import op
import sqlalchemy as sa

revision = "20261213_0005"
down_revision = "20261210_0004"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("engineering_memories", sa.Column("embedding", sa.JSON(), nullable=True))
    op.add_column("engineering_memories", sa.Column("embedding_model", sa.String(100), nullable=True))

def downgrade() -> None:
    op.drop_column("engineering_memories", "embedding_model")
    op.drop_column("engineering_memories", "embedding")
