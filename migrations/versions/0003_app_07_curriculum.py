"""APP-07 discipline catalog and curriculum items."""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "disciplines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f("ck_disciplines_name_not_blank")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_disciplines")),
        sa.UniqueConstraint("name", name=op.f("uq_disciplines_name")),
    )
    op.create_table(
        "curriculum_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("discipline_id", sa.Uuid(), nullable=False),
        sa.Column("specialty", sa.String(128), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("hours", sa.Integer(), nullable=False),
        sa.Column("reporting_form", sa.String(64), nullable=False),
        sa.CheckConstraint("length(trim(specialty)) > 0", name=op.f("ck_curriculum_items_specialty_not_blank")),
        sa.CheckConstraint("semester > 0", name=op.f("ck_curriculum_items_semester_positive")),
        sa.CheckConstraint("hours > 0", name=op.f("ck_curriculum_items_hours_positive")),
        sa.CheckConstraint(
            "length(trim(reporting_form)) > 0", name=op.f("ck_curriculum_items_reporting_form_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["discipline_id"], ["disciplines.id"],
            name=op.f("fk_curriculum_items_discipline_id_disciplines"), ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_curriculum_items")),
    )
    op.create_index(op.f("ix_curriculum_items_discipline_id"), "curriculum_items", ["discipline_id"])


def downgrade():
    op.drop_table("curriculum_items")
    op.drop_table("disciplines")
