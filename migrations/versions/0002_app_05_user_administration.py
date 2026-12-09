"""APP-05 teacher profiles and password reset state."""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("auth_version", sa.Integer(), server_default="0", nullable=False))
    op.add_column(
        "users", sa.Column("password_reset_pending", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.create_table(
        "teachers",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_teachers_user_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_teachers")),
    )
    op.execute("INSERT INTO teachers (user_id) SELECT id FROM users WHERE role = 'teacher'")


def downgrade():
    op.drop_table("teachers")
    op.drop_column("users", "password_reset_pending")
    op.drop_column("users", "auth_version")
