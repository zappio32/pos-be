from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, SecretStr, StringConstraints, field_validator


def _validate_user_identifier(value: str) -> str:
    if value.count("@") > 1:
        raise ValueError("User ID may contain at most one @")
    return value


UserIdentifier = Annotated[
    str,
    StringConstraints(
        min_length=3,
        max_length=40,
        pattern=r"^[A-Za-z0-9._@-]+$",
        strip_whitespace=True,
    ),
    AfterValidator(_validate_user_identifier),
]


class LoginRequest(BaseModel):
    tenant_code: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    user_identifier: UserIdentifier
    password: SecretStr

    @field_validator("password")
    @classmethod
    def limit_login_password_length(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) > 128:
            raise ValueError("Password must contain no more than 128 characters")
        return value


class PasswordInput(BaseModel):
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if not 12 <= len(password) <= 128:
            raise ValueError("Password must contain between 12 and 128 characters")
        return value


class AcceptInviteRequest(BaseModel):
    token: Annotated[str, StringConstraints(min_length=40, max_length=128)]
    password: SecretStr | None = None

    @field_validator("password")
    @classmethod
    def validate_optional_password_length(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not 12 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Password must contain between 12 and 128 characters")
        return value


class ResetPasswordRequest(PasswordInput):
    token: Annotated[str, StringConstraints(min_length=40, max_length=128)]


class LoginResponse(BaseModel):
    user_id: str
    name: str
    tenant_id: str
    tenant_name: str
    role_code: str


class SessionLocation(BaseModel):
    id: UUID
    name: str
    code: str | None
    location_type: str
    active: bool


class SessionResponse(LoginResponse):
    permissions: list[str]
    current_location_id: str | None
    locations: list[SessionLocation]


class SelectLocationRequest(BaseModel):
    location_id: UUID
