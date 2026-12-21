"""Encrypt patient names and DOB (D-06); care-team access via patient_doctors (D-08).

Data migration: existing rows are encrypted with the keys configured at migration time
(CARDIOLINK_FIELD_ENCRYPTION_KEY / CARDIOLINK_BLIND_INDEX_KEY). Downgrade decrypts them.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""
from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa

from alembic import op
from app.core import crypto

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAMES = ("first_name", "last_name", "first_name_ar", "last_name_ar")


def _enc(value: str, field: str) -> bytes:
    return crypto.encrypt(value, context=f"patients.{field}")


def upgrade() -> None:
    conn = op.get_bind()

    # ---- patients: encrypted names / DOB ---------------------------------------------
    for f in NAMES + ("date_of_birth",):
        op.add_column("patients", sa.Column(f"{f}_enc", sa.LargeBinary(), nullable=True))
    op.add_column("patients", sa.Column("dob_bidx", sa.String(64), nullable=True))
    op.create_table(
        "patient_search_tokens",
        sa.Column("patient_id", sa.UUID(), nullable=False),
        sa.Column("token_bidx", sa.String(64), nullable=False),
        sa.Column("hospital_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"],
                                name=op.f("fk_patient_search_tokens_patient_id_patients"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"],
                                name=op.f("fk_patient_search_tokens_hospital_id_hospitals"),
                                ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("patient_id", "token_bidx", name=op.f("pk_patient_search_tokens")),
    )
    op.create_index("ix_patient_search_tokens_lookup", "patient_search_tokens",
                    ["hospital_id", "token_bidx"])

    rows = conn.execute(sa.text(
        "SELECT id, hospital_id, first_name, last_name, first_name_ar, last_name_ar, "
        "date_of_birth FROM patients")).mappings().all()
    for r in rows:
        values: dict[str, object] = {"id": r["id"]}
        for f in NAMES:
            values[f] = _enc(r[f], f) if r[f] else None
        dob: date = r["date_of_birth"]
        values["dob"] = _enc(dob.isoformat(), "date_of_birth")
        values["dob_bidx"] = crypto.blind_index(dob.isoformat(),
                                                context=f"patients.dob:{r['hospital_id']}")
        conn.execute(sa.text(
            "UPDATE patients SET first_name_enc=:first_name, last_name_enc=:last_name, "
            "first_name_ar_enc=:first_name_ar, last_name_ar_enc=:last_name_ar, "
            "date_of_birth_enc=:dob, dob_bidx=:dob_bidx WHERE id=:id"), values)
        for token in crypto.name_tokens(*(r[f] for f in NAMES)):
            conn.execute(sa.text(
                "INSERT INTO patient_search_tokens (patient_id, token_bidx, hospital_id) "
                "VALUES (:p, :t, :h)"),
                {"p": r["id"], "h": r["hospital_id"],
                 "t": crypto.name_token_index(token, hospital_id=str(r["hospital_id"]))})

    for col in ("first_name_enc", "last_name_enc", "date_of_birth_enc", "dob_bidx"):
        op.alter_column("patients", col, nullable=False)
    op.drop_index("ix_patients_hospital_last_name", table_name="patients")
    for f in NAMES + ("date_of_birth",):
        op.drop_column("patients", f)
    op.create_index("ix_patients_hospital_dob_bidx", "patients", ["hospital_id", "dob_bidx"])

    # ---- patient_doctors: care team (physicians and nurses) ----------------------------
    op.alter_column("patient_doctors", "physician_id", new_column_name="staff_user_id")
    op.execute("ALTER TABLE patient_doctors RENAME CONSTRAINT "
               "fk_patient_doctors_physician_id_users TO fk_patient_doctors_staff_user_id_users")
    op.execute("ALTER INDEX ix_patient_doctors_physician_id "
               "RENAME TO ix_patient_doctors_staff_user_id")
    op.add_column("patient_doctors", sa.Column("care_role", sa.String(16), nullable=True))
    op.execute("UPDATE patient_doctors pd SET care_role = u.role FROM users u "
               "WHERE u.id = pd.staff_user_id")
    op.alter_column("patient_doctors", "care_role", nullable=False)
    op.create_check_constraint("care_role_valid", "patient_doctors",
                               "care_role IN ('physician', 'nurse')")
    op.create_check_constraint("primary_is_physician", "patient_doctors",
                               "NOT is_primary OR care_role = 'physician'")
    op.add_column("patient_doctors", sa.Column("assigned_by_id", sa.UUID(), nullable=True))
    op.create_foreign_key(op.f("fk_patient_doctors_assigned_by_id_users"), "patient_doctors",
                          "users", ["assigned_by_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    conn = op.get_bind()
    op.drop_constraint(op.f("fk_patient_doctors_assigned_by_id_users"), "patient_doctors",
                       type_="foreignkey")
    op.drop_column("patient_doctors", "assigned_by_id")
    op.drop_constraint("primary_is_physician", "patient_doctors",
                       type_="check")
    op.drop_constraint("care_role_valid", "patient_doctors", type_="check")
    # Nurse assignments cannot be represented in the old schema.
    op.execute("DELETE FROM patient_doctors WHERE care_role <> 'physician'")
    op.drop_column("patient_doctors", "care_role")
    op.execute("ALTER INDEX ix_patient_doctors_staff_user_id "
               "RENAME TO ix_patient_doctors_physician_id")
    op.execute("ALTER TABLE patient_doctors RENAME CONSTRAINT "
               "fk_patient_doctors_staff_user_id_users TO fk_patient_doctors_physician_id_users")
    op.alter_column("patient_doctors", "staff_user_id", new_column_name="physician_id")

    op.drop_index("ix_patients_hospital_dob_bidx", table_name="patients")
    for f in NAMES:
        op.add_column("patients", sa.Column(f, sa.String(100), nullable=True))
    op.add_column("patients", sa.Column("date_of_birth", sa.Date(), nullable=True))
    rows = conn.execute(sa.text(
        "SELECT id, first_name_enc, last_name_enc, first_name_ar_enc, last_name_ar_enc, "
        "date_of_birth_enc FROM patients")).mappings().all()
    for r in rows:
        values: dict[str, object] = {"id": r["id"]}
        for f in NAMES:
            enc = r[f"{f}_enc"]
            values[f] = crypto.decrypt(enc, context=f"patients.{f}") if enc else None
        values["dob"] = date.fromisoformat(
            crypto.decrypt(r["date_of_birth_enc"], context="patients.date_of_birth"))
        conn.execute(sa.text(
            "UPDATE patients SET first_name=:first_name, last_name=:last_name, "
            "first_name_ar=:first_name_ar, last_name_ar=:last_name_ar, date_of_birth=:dob "
            "WHERE id=:id"), values)
    for col in ("first_name", "last_name", "date_of_birth"):
        op.alter_column("patients", col, nullable=False)
    for f in NAMES + ("date_of_birth",):
        op.drop_column("patients", f"{f}_enc")
    op.drop_column("patients", "dob_bidx")
    op.create_index("ix_patients_hospital_last_name", "patients", ["hospital_id", "last_name"])
    op.drop_index("ix_patient_search_tokens_lookup", table_name="patient_search_tokens")
    op.drop_table("patient_search_tokens")
