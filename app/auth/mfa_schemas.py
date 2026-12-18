from pydantic import BaseModel, Field


class MfaEnrollRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class MfaConfirmRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=128)


class MfaLoginVerifyRequest(BaseModel):
    challenge_token: str = Field(min_length=20, max_length=256)
    code: str = Field(min_length=6, max_length=128)


class MfaChallengeResponse(BaseModel):
    mfa_required: bool = True
    challenge_token: str
    expires_in: int = 300


class MfaEnrollmentResponse(BaseModel):
    secret: str
    otpauth_uri: str
    message: str = "Scan the QR code or enter the secret, then confirm with an authenticator code."


class MfaEnabledResponse(BaseModel):
    enabled: bool
    recovery_codes: list[str]


class MfaStatusResponse(BaseModel):
    enabled: bool
    remaining_recovery_codes: int
