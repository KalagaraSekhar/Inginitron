"""Username rules shared by registration, profile updates and generated defaults."""
import re
from uuid import uuid4

USERNAME_MIN = 3
USERNAME_MAX = 30
_USERNAME = re.compile(r"[a-z][a-z0-9_-]{2,29}")


def normalize_username(value: str) -> str:
    """Usernames are stored in lower case, so uniqueness ignores letter case."""
    username = value.strip().lower()
    if not _USERNAME.fullmatch(username):
        raise ValueError(
            "Username must be 3 to 30 characters, start with a letter, and use "
            "only letters, numbers, hyphens and underscores."
        )
    return username


def generated_username() -> str:
    """Fallback for API clients that register without choosing a username."""
    return f"user-{uuid4().hex[:12]}"
