"""Pluggable document signing.

A backend turns "this user signs these exact file bytes" into a stored
Signature. The development stub confirms the user's password; a real
E-IMZO backend would verify a PKCS#7 signature made by the user's key.
"""


class SigningError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = str(message)
        self.status = status


class SignatureBackend:
    #: Stored in Signature.backend
    name = "base"
    #: Whether signatures from this backend are legally binding
    is_legal = False
    #: Name of the front-end adapter (static/js/signing/<client>.js)
    client = "stub"

    def challenge(self, step, file_sha256):
        """Data the browser needs to produce a signature (returned as JSON)."""
        return {"sha256": file_sha256}

    def sign(self, request, step, file_sha256, payload):
        """Return (signature_data: str, certificate_info: dict) or raise SigningError."""
        raise NotImplementedError

    def verify(self, signature):
        """True if a stored signature is still valid for its file."""
        raise NotImplementedError
