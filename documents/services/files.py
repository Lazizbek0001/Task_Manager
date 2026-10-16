import hashlib

from django.utils import timezone

from documents.models import DocumentEvent, DocumentFile
from documents.validators import clean_filename, validate_upload


def add_file(document, upload, user, profile=None, role="attachment"):
    """Validate and store one uploaded file. Caller handles permissions and the transaction."""
    validate_upload(upload)

    digest = hashlib.sha256()
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)

    name = clean_filename(upload.name)
    version = document.files.filter(original_name=name).count() + 1
    stored = DocumentFile(
        document=document,
        original_name=name,
        size=upload.size,
        sha256=digest.hexdigest(),
        content_type=(getattr(upload, "content_type", "") or "")[:120],
        role=role,
        version=version,
        uploaded_by=profile,
        uploaded_by_user=user,
        uploaded_at=timezone.now(),
    )
    stored.file.save(name, upload, save=False)
    stored.save()
    DocumentEvent.objects.create(
        document=document, kind="file_added", actor=profile, actor_user=user,
        payload={"file_id": stored.pk, "name": name, "version": version},
    )
    return stored
