from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from pos_api.db.base import Base


class HRRecruitmentSource(Base):
    __tablename__ = "hr_recruitment_source"
    __table_args__ = (Index("ix_hr_recruitment_source_tenant", "tenant_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HRRequisition(Base):
    __tablename__ = "hr_requisition"
    __table_args__ = (
        CheckConstraint("status IN ('Open', 'Filled', 'Closed')", name="ck_hr_requisition_status"),
        Index("ix_hr_requisition_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_department.id")
    )
    designation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_designation.id")
    )
    location_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("business_location.id")
    )
    people_needed: Mapped[int] = mapped_column(nullable=False, default=1)
    needed_by: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Open")
    published: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class HRCandidate(Base):
    __tablename__ = "hr_candidate"
    __table_args__ = (Index("ix_hr_candidate_tenant_name", "tenant_id", "full_name"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_recruitment_source.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HRApplication(Base):
    __tablename__ = "hr_application"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Applied', 'Screening', 'Shortlisted', 'Interviewed', 'Selected', "
            "'Offer letter approval', 'Offer sent', 'Move to onboarding', 'Hired', 'Closed')",
            name="ck_hr_application_status",
        ),
        Index("ix_hr_application_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    requisition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_requisition.id", ondelete="CASCADE"), nullable=False
    )
    candidate_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_candidate.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Applied")
    applied_at: Mapped[date] = mapped_column(Date, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class HROffer(Base):
    __tablename__ = "hr_offer"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Draft', 'Approval', 'Sent', 'Accepted', 'Declined')",
            name="ck_hr_offer_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_application.id", ondelete="CASCADE"), nullable=False
    )
    offered_salary: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    starts_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Draft")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HRAppraisalCycle(Base):
    __tablename__ = "hr_appraisal_cycle"
    __table_args__ = (Index("ix_hr_appraisal_cycle_tenant", "tenant_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)


class HRAppraisal(Base):
    __tablename__ = "hr_appraisal"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Draft', 'Submitted', 'Approved', 'Appealed')",
            name="ck_hr_appraisal_status",
        ),
        Index("ix_hr_appraisal_tenant_employee", "tenant_id", "employee_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    cycle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_appraisal_cycle.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Draft")
    result: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HRKpi(Base):
    __tablename__ = "hr_kpi"
    __table_args__ = (Index("ix_hr_kpi_tenant_designation", "tenant_id", "designation_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text)
    better_when: Mapped[str | None] = mapped_column(Text)
    measurement_description: Mapped[str | None] = mapped_column(Text)
    designation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_designation.id")
    )
    active: Mapped[bool] = mapped_column(nullable=False, default=True)


class HRObjective(Base):
    __tablename__ = "hr_objective"
    __table_args__ = (Index("ix_hr_objective_tenant_employee", "tenant_id", "employee_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Open")


class HRKpiUpdate(Base):
    __tablename__ = "hr_kpi_update"
    __table_args__ = (Index("ix_hr_kpi_update_tenant_employee", "tenant_id", "employee_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    kpi_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_kpi.id", ondelete="CASCADE"), nullable=False
    )
    recorded_at: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id")
    )


class HRImprovementPlan(Base):
    __tablename__ = "hr_improvement_plan"
    __table_args__ = (
        CheckConstraint("status IN ('Open', 'Closed')", name="ck_hr_improvement_plan_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    plan: Mapped[str] = mapped_column(Text, nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Open")


class HRAttendance(Base):
    __tablename__ = "hr_attendance"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Present', 'Absent', 'Late', 'Leave')", name="ck_hr_attendance_status"
        ),
        Index(
            "ix_hr_attendance_tenant_employee_date", "tenant_id", "employee_id", "attendance_date"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    late: Mapped[bool] = mapped_column(nullable=False, default=False)
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HREmployeeDocument(Base):
    __tablename__ = "hr_employee_document"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Active', 'Expired', 'Renewal required')",
            name="ck_hr_employee_document_status",
        ),
        Index("ix_hr_employee_document_tenant_expiry", "tenant_id", "expiry_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(Text, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(Text)
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    file_name: Mapped[str | None] = mapped_column(Text)


class HREmployeeContract(Base):
    __tablename__ = "hr_employee_contract"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Active', 'Expired', 'Draft')", name="ck_hr_employee_contract_status"
        ),
        Index("ix_hr_employee_contract_tenant_end", "tenant_id", "end_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    contract_type: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    renewal_information: Mapped[str | None] = mapped_column(Text)


class HRProChecklistTemplate(Base):
    __tablename__ = "hr_pro_checklist_template"
    __table_args__ = (Index("ix_hr_pro_checklist_template_tenant", "tenant_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    process_type: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)


class HRProProcess(Base):
    __tablename__ = "hr_pro_process"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Started', 'In progress', 'Completed', 'Cancelled')",
            name="ck_hr_pro_process_status",
        ),
        Index("ix_hr_pro_process_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    template_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hr_pro_checklist_template.id", ondelete="RESTRICT"),
        nullable=False,
    )
    responsible_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Started")
    started_at: Mapped[date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[date | None] = mapped_column(Date)
    fees: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)


class HRProProcessStep(Base):
    __tablename__ = "hr_pro_process_step"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Pending', 'Completed', 'Overdue')", name="ck_hr_pro_process_step_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    process_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_pro_process.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending")
    completed_at: Mapped[date | None] = mapped_column(Date)


class HRInsuranceProvider(Base):
    __tablename__ = "hr_insurance_provider"
    __table_args__ = (Index("ix_hr_insurance_provider_tenant", "tenant_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)


class HRInsurancePolicy(Base):
    __tablename__ = "hr_insurance_policy"
    __table_args__ = (Index("ix_hr_insurance_policy_tenant", "tenant_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    provider_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hr_insurance_provider.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    policy_type: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)


class HREmployeeInsurance(Base):
    __tablename__ = "hr_employee_insurance"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Active', 'Expired', 'Cancelled')", name="ck_hr_employee_insurance_status"
        ),
        Index("ix_hr_employee_insurance_tenant_end", "tenant_id", "coverage_end"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr_employee.id", ondelete="CASCADE"), nullable=False
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hr_insurance_policy.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_reference: Mapped[str | None] = mapped_column(Text)
    coverage_start: Mapped[date] = mapped_column(Date, nullable=False)
    coverage_end: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
