"""Development signing: the signer confirms with their own password.

NOT a legal electronic signature. It proves only that the logged-in user
re-entered their password for these exact file bytes.
"""
import hashlib
import hmac

from django.conf import settings
from django.utils.translation import gettext as _

from approvals.signing.base import SignatureBackend, SigningError

MAX_ATTEMPTS = 5


class StubPasswordBackend(SignatureBackend):
    name = "stub-password"
    is_legal = False
    client = "stub"

    def _mac(self, step, file_sha256):
        message = f"{step.pk}:{step.profile_id}:{file_sha256}".encode()
        return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()

    def sign(self, request, step, file_sha256, payload):
        key = f"stub-sign-attempts-{step.pk}"
        attempts = request.session.get(key, 0)
        if attempts >= MAX_ATTEMPTS:
            raise SigningError(_("Too many wrong passwords. Log in again to sign."), status=429)
        if not request.user.check_password(payload.get("password") or ""):
            request.session[key] = attempts + 1
            raise SigningError(_("Wrong password."), status=403)
        request.session.pop(key, None)
        return self._mac(step, file_sha256), {"subject": request.user.get_username(), "backend": self.name}

    def verify(self, signature):
        return hmac.compare_digest(signature.signature_data, self._mac(signature.step, signature.content_sha256))
