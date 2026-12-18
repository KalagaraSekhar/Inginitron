from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.auth.usernames import normalize_username


def _clean_full_name(value: str) -> str | None:
    """Collapse whitespace; an empty name clears the field."""
    name = " ".join(value.split())
    if not name.isprintable():
        raise ValueError("Full name contains characters that cannot be displayed.")
    return name or None


Username = Annotated[str, AfterValidator(normalize_username)]
FullName = Annotated[str, Field(max_length=100), AfterValidator(_clean_full_name)]

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    # Optional so clients released before usernames existed can still register.
    username: Username | None = None
    full_name: FullName | None = None
    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.strip().lower()
    @model_validator(mode="after")
    def password_is_not_guessable(self):
        lowered = self.password.lower()
        if len(set(self.password)) < 5:
            raise ValueError("Password repeats too few characters.")
        for part in (self.username, self.email.partition("@")[0]):
            if part and len(part) >= 4 and part in lowered:
                raise ValueError("Password must not contain your username or email name.")
        return self

class ProfileUpdate(BaseModel):
    """Only the fields that are sent change. Sending a blank full name clears it."""
    username: Username | None = None
    full_name: FullName | None = None

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.strip().lower()

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: EmailStr
    username: str
    full_name: str | None = None
    role: str
    is_active: bool

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
