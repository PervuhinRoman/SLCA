"""APP-08 grade journal."""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "grades",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("discipline_id", sa.Uuid(), nullable=False),
        sa.Column("academic_year", sa.Integer(), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.CheckConstraint("academic_year BETWEEN 1 AND 9998", name=op.f("ck_grades_academic_year")),
        sa.CheckConstraint("semester IN (1, 2)", name=op.f("ck_grades_semester")),
        sa.CheckConstraint("value BETWEEN 2 AND 5", name=op.f("ck_grades_value")),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name=op.f("fk_grades_student_id_students"), ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["discipline_id"], ["disciplines.id"],
            name=op.f("fk_grades_discipline_id_disciplines"), ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_grades")),
    )
    op.create_index(op.f("ix_grades_student_id"), "grades", ["student_id"])
    op.create_index(op.f("ix_grades_discipline_id"), "grades", ["discipline_id"])


def downgrade():
    op.drop_table("grades")
