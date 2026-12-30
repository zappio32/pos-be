from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from pos_api.db.base import Base

BUILT_IN_ROLES: tuple[tuple[str, str], ...] = (
    ("owner", "Owner"),
    ("accountant", "Accountant"),
    ("admin", "Admin"),
    ("auditor", "Auditor"),
    ("cashier", "Cashier"),
    ("expense_manager", "Expense Manager"),
    ("fleet_manager", "Fleet Manager"),
    ("hr_manager", "HR Manager"),
    ("hr_officer", "HR Officer"),
    ("internal_auditor", "Internal Auditor"),
    ("marketing_manager", "Marketing Manager"),
    ("sales_executive", "Sales Executive"),
    ("store_manager", "Store Manager"),
)
BUILT_IN_ROLE_CODES = tuple(code for code, _ in BUILT_IN_ROLES)


class Tenant(Base):
    __tablename__ = "tenant"
    __table_args__ = (
        UniqueConstraint("code", name="uq_tenant_code"),
        CheckConstraint(
            "vat_trn IS NULL OR length(vat_trn) = 15",
            name="ck_tenant_vat_trn_length",
        ),
        CheckConstraint(
            "emirate IS NULL OR emirate IN "
            "('Abu Dhabi', 'Dubai', 'Sharjah', 'Ajman', 'Umm Al Quwain', "
            "'Ras Al Khaimah', 'Fujairah')",
            name="ck_tenant_emirate",
        ),
        CheckConstraint(
            "jurisdiction IS NULL OR jurisdiction IN ('Mainland', 'Free zone', 'Designated zone')",
            name="ck_tenant_jurisdiction",
        ),
        CheckConstraint(
            "business_type IS NULL OR business_type IN "
            "('Retail', 'General retail', 'Grocery and supermarket', "
            "'Fashion and apparel', 'Electronics and mobiles', 'Department store', "
            "'Furniture', 'Modular furniture', 'Modular kitchens', 'Tiles and flooring', "
            "'Sanitary ware and bathrooms', 'Building materials')",
            name="ck_tenant_business_type",
        ),
        Index(
            "uq_tenant_code_ci",
            text("lower(trim(code))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str | None] = mapped_column(String(40))
    name_ar: Mapped[str | None] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(String(50))
    registered_address: Mapped[str | None] = mapped_column(Text)
    vat_trn: Mapped[str | None] = mapped_column(String(15))
    vat_registered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    emirate: Mapped[str | None] = mapped_column(String(30))
    jurisdiction: Mapped[str | None] = mapped_column(String(30))
    business_type: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class UserAccount(Base):
    __tablename__ = "user_account"
    __table_args__ = (
        CheckConstraint(
            "account_status IN ('pending', 'active', 'disabled')",
            name="ck_user_account_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    account_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class TenantMembership(Base):
    __tablename__ = "tenant_membership"
    __table_args__ = (
        CheckConstraint(
            "membership_status IN ('invited', 'active', 'disabled')",
            name="ck_tenant_membership_status",
        ),
        CheckConstraint(
            "role_code IS NULL OR role_code IN "
            "('owner', 'accountant', 'admin', 'auditor', 'cashier', "
            "'expense_manager', 'fleet_manager', 'hr_manager', 'hr_officer', "
            "'internal_auditor', 'marketing_manager', 'sales_executive', 'store_manager')",
            name="ck_tenant_membership_builtin_role",
        ),
        Index(
            "uq_tenant_membership_user_identifier_ci",
            "tenant_id",
            text("lower(trim(user_identifier))"),
            unique=True,
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    user_identifier: Mapped[str | None] = mapped_column(Text)
    role_code: Mapped[str | None] = mapped_column(ForeignKey("system_role.code"))
    membership_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    login_failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    login_failure_window_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    login_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SystemRole(Base):
    __tablename__ = "system_role"

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)


class BusinessLocation(Base):
    __tablename__ = "business_location"
    __table_args__ = (
        CheckConstraint(
            "location_type IN ('branch', 'store', 'office', 'warehouse')",
            name="ck_business_location_type",
        ),
        CheckConstraint(
            "emirate IS NULL OR emirate IN "
            "('Abu Dhabi', 'Dubai', 'Sharjah', 'Ajman', 'Umm Al Quwain', "
            "'Ras Al Khaimah', 'Fujairah')",
            name="ck_business_location_emirate",
        ),
        UniqueConstraint("tenant_id", "id"),
        Index("ix_business_location_tenant_id", "tenant_id"),
        Index(
            "uq_business_location_tenant_code_ci",
            "tenant_id",
            text("lower(trim(code))"),
            unique=True,
            postgresql_where=text("code IS NOT NULL AND trim(code) <> ''"),
            sqlite_where=text("code IS NOT NULL AND trim(code) <> ''"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str | None] = mapped_column(Text)
    name_ar: Mapped[str | None] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    address_ar: Mapped[str | None] = mapped_column(Text)
    emirate: Mapped[str | None] = mapped_column(String(30))
    location_type: Mapped[str] = mapped_column(String(20), nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MembershipLocation(Base):
    __tablename__ = "membership_location"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["business_location.tenant_id", "business_location.id"],
            ondelete="CASCADE",
        ),
        Index("ix_membership_location_location", "tenant_id", "location_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuthSession(Base):
    __tablename__ = "auth_session"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "current_location_id"],
            ["business_location.tenant_id", "business_location.id"],
            name="fk_auth_session_location_tenant",
            ondelete="CASCADE",
        ),
        Index("ix_auth_session_user_active", "user_id", "revoked_at"),
        Index("ix_auth_session_tenant_user", "tenant_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    current_location_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IdentityToken(Base):
    __tablename__ = "identity_token"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "purpose IN ('invite', 'password_reset')",
            name="ck_identity_token_purpose",
        ),
        Index("ix_identity_token_membership", "tenant_id", "user_id", "purpose"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SecurityAuditEvent(Base):
    __tablename__ = "security_audit_event"
    __table_args__ = (
        Index("ix_security_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_security_audit_actor_created", "actor_user_id", "created_at"),
        Index(
            "ix_security_audit_employee_history",
            "tenant_id",
            "target_employee_id",
            "created_at",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "target_employee_id"],
            ["hr_employee.tenant_id", "hr_employee.id"],
            name="fk_security_audit_employee_tenant",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    target_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    target_employee_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    location_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_ip: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, object] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
