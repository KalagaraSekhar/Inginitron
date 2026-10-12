
from demo_app.auth import authenticate, get_profile


def test_authenticate_with_bearer_token():
    assert authenticate("Bearer devpilot-demo-token") == 200


def test_profile_endpoint_with_bearer_token():
    response = get_profile("Bearer devpilot-demo-token")
    assert response["status"] == 200
