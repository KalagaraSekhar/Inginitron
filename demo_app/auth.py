EXPECTED_TOKEN = "devpilot-demo-token"


def authenticate(authorization_header: str | None) -> int:
    if not authorization_header:
        return 401

    # Corrected bug: the header is compared with the token
    # after removing the "Bearer " prefix.
    if authorization_header.startswith("Bearer "):
        token = authorization_header.split("Bearer ")[1]
        if token == EXPECTED_TOKEN:
            return 200

    return 401


def get_profile(authorization_header: str | None) -> dict:
    status = authenticate(authorization_header)

    if status == 401:
        return {
            "status": 401,
            "message": "Unauthorized",
        }

    return {
        "status": 200,
        "user": "DevPilot Demo User",
    }
