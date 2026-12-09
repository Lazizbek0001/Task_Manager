"""Talking to one-face: OIDC login (Authlib) and the user-management API."""
import requests
from authlib.integrations.django_client import OAuth
from django.conf import settings

oauth = OAuth()
oauth.register(
    "oneface",
    client_id=settings.ONEFACE_CLIENT_ID,
    client_secret=settings.ONEFACE_CLIENT_SECRET,
    server_metadata_url=f"{settings.ONEFACE_URL}/o/.well-known/openid-configuration",
    client_kwargs={"scope": "openid profile email", "code_challenge_method": "S256"},
)

ERRORS = {
    "username_taken": "This username is already used by another one-face account.",
    "email_taken": "This email is already used by another one-face account.",
    "not_found": "This user is not linked to one-face.",
    "unauthorized": "Task Manager is not allowed to manage one-face users (check the client credentials).",
}


class OneFaceError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(ERRORS.get(code, f"one-face error: {code}"))


def _post(path, data):
    try:
        r = requests.post(
            f"{settings.ONEFACE_URL}{path}",
            json=data,
            auth=(settings.ONEFACE_CLIENT_ID, settings.ONEFACE_CLIENT_SECRET),
            timeout=10,
        )
    except requests.RequestException:
        raise OneFaceError("one-face is unreachable, try again later")
    try:
        body = r.json()
    except ValueError:
        body = {}
    if not r.ok:
        raise OneFaceError(body.get("error", f"HTTP {r.status_code}"))
    return body


def create_user(*, username, password=None, password_hash=None, first_name="", last_name="", email=""):
    """Create the account in one-face and return its `sub`."""
    data = {"username": username, "first_name": first_name, "last_name": last_name, "email": email}
    if password_hash:
        data["password_hash"] = password_hash
    else:
        data["password"] = password
    return _post("/api/users/", data)["sub"]


def update_user(sub, **fields):
    """Update fields (username, first_name, last_name, email, password) of a linked user."""
    return _post(f"/api/users/{sub}/", fields)



def report_account(sub, user):
    """Tell one-face that one-face user <sub> owns this local account (shown on its home page)."""
    return _post("/api/accounts/", {"sub": sub, "account_id": str(user.pk), "label": user.username})


def unreport_account(sub, user_id):
    return _post("/api/accounts/remove/", {"sub": sub, "account_id": str(user_id)})
