"""Upload checks for document files: size, extension whitelist and file signature."""
import re
from pathlib import Path

from django.conf import settings
from django.utils.translation import gettext as _

from documents.services.errors import ServiceError

# Leading bytes each allowed extension must start with (None = plain text, no signature).
_SIGNATURES = {
    "pdf": (b"%PDF",),
    "docx": (b"PK\x03\x04",),
    "xlsx": (b"PK\x03\x04",),
    "odt": (b"PK\x03\x04",),
    "ods": (b"PK\x03\x04",),
    "doc": (b"\xd0\xcf\x11\xe0",),
    "xls": (b"\xd0\xcf\x11\xe0",),
    "rtf": (b"{\\rtf",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "txt": None,
}

_UNSAFE = re.compile(r"[^\w.\- ()\[\]]+", re.UNICODE)


def clean_filename(name):
    name = Path(name or "file").name
    name = _UNSAFE.sub("_", name).strip(" .") or "file"
    return name[:200]


def validate_upload(upload):
    """Raise ServiceError if the uploaded file is too big, of a forbidden type or disguised."""
    max_bytes = settings.EDO_MAX_UPLOAD_MB * 1024 * 1024
    if upload.size > max_bytes:
        raise ServiceError(_("File is too large. Maximum size: %(size)s MB.") % {"size": settings.EDO_MAX_UPLOAD_MB})
    if upload.size == 0:
        raise ServiceError(_("File is empty."))

    ext = Path(upload.name or "").suffix.lower().lstrip(".")
    if ext not in settings.EDO_ALLOWED_EXTENSIONS or ext not in _SIGNATURES:
        raise ServiceError(_("This file type is not allowed."))

    signatures = _SIGNATURES[ext]
    head = upload.read(16)
    upload.seek(0)
    if signatures is None:
        if b"\x00" in head:
            raise ServiceError(_("File content does not match its extension."))
    elif not any(head.startswith(sig) for sig in signatures):
        raise ServiceError(_("File content does not match its extension."))
    return ext
