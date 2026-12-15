import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.auth.database import get_db
from app.auth.models import User
from app.auth.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)

def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(401, "Invalid or missing access token.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, RuntimeError):
        raise unauthorized
    user = db.query(User).filter(User.id == payload.get("sub")).one_or_none()
    if user is None or not user.is_active:
        raise unauthorized
    return user
