"""APP-09 teacher discipline assignments."""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "teaching_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("discipline_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teaching_assignments")),
        sa.UniqueConstraint("teacher_id", "discipline_id", name=op.f("uq_teaching_assignments_teacher_discipline")),
        sa.ForeignKeyConstraint(
            ["teacher_id"], ["teachers.user_id"],
            name=op.f("fk_teaching_assignments_teacher_id_teachers"), ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["discipline_id"], ["disciplines.id"],
            name=op.f("fk_teaching_assignments_discipline_id_disciplines"), ondelete="RESTRICT",
        ),
    )
    op.create_index(op.f("ix_teaching_assignments_discipline_id"), "teaching_assignments", ["discipline_id"])


def downgrade():
    op.drop_table("teaching_assignments")
