from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from pos_api.db.base import Base


class Employee(Base):
    __tablename__ = "hr_employee"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status IS NULL OR status IN ('Joining', 'Active', 'Left')",
            name="ck_hr_employee_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "login_user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            name="fk_hr_employee_login_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "work_location_id"],
            ["business_location.tenant_id", "business_location.id"],
            name="fk_hr_employee_work_location_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "department_id"],
            ["hr_department.tenant_id", "hr_department.id"],
            name="fk_hr_employee_department_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "designation_id"],
            ["hr_designation.tenant_id", "hr_designation.id"],
            name="fk_hr_employee_designation_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reports_to_id"],
            ["hr_employee.tenant_id", "hr_employee.id"],
            name="fk_hr_employee_manager_tenant",
            ondelete="RESTRICT",
        ),
        Index("ix_hr_employee_tenant_name", "tenant_id", "full_name"),
        Index("ix_hr_employee_tenant_location", "tenant_id", "work_location_id"),
        Index("ix_hr_employee_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    login_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    employer_registration: Mapped[str | None] = mapped_column(Text)
    visa_sponsor: Mapped[str | None] = mapped_column(Text)
    work_location_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    designation_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    department_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    reports_to_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str | None] = mapped_column(String(20))
    joining_date: Mapped[date | None] = mapped_column(Date)
    leaving_date: Mapped[date | None] = mapped_column(Date)
    leaving_reason: Mapped[str | None] = mapped_column(Text)
    mobile: Mapped[str | None] = mapped_column(String(50))
    work_email: Mapped[str | None] = mapped_column(Text)
    nationality: Mapped[str | None] = mapped_column(Text)
    arabic_name: Mapped[str | None] = mapped_column(Text)
    known_as: Mapped[str | None] = mapped_column(Text)
    gender: Mapped[str | None] = mapped_column(Text)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    marital_status: Mapped[str | None] = mapped_column(Text)
    work_schedule: Mapped[str | None] = mapped_column(Text)
    grade: Mapped[str | None] = mapped_column(Text)
    person_id_in_wps: Mapped[str | None] = mapped_column(Text)
    personal_email: Mapped[str | None] = mapped_column(Text)
    home_address: Mapped[str | None] = mapped_column(Text)
    emergency_contact_name: Mapped[str | None] = mapped_column(Text)
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(50))
    emergency_relationship: Mapped[str | None] = mapped_column(Text)
    paid_by: Mapped[str | None] = mapped_column(Text)
    bank_or_exchange_house: Mapped[str | None] = mapped_column(Text)
    iban: Mapped[str | None] = mapped_column(Text)
    card_or_account_number: Mapped[str | None] = mapped_column(Text)
    commission_on_own_sales: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))
    bank_routing_code: Mapped[str | None] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
