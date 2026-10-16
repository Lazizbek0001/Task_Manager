"""Small helpers to build test data for document tests."""
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from documents.models import DocumentType, EdoCapability
from organizations.models import Branch, Organization
from profiles.models import Profile

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def org_with_branches(name="Org", branches=("Main",)):
    org = Organization.objects.create(name=name)
    return org, [Branch.objects.create(organization=org, name=b) for b in branches]


def profile(username, org, branch=None, role="member", registrar=False, head=False):
    p = Profile.objects.create(
        user=User.objects.create_user(username=username, password="pass-12345"),
        name=username.title(), organization=org, branch=branch, role=role,
    )
    if registrar or head:
        EdoCapability.objects.create(profile=p, is_registrar=registrar, is_head=head)
    return p


def pdf(name="letter.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def doc_type():
    return DocumentType.objects.filter(organization__isnull=True, code="letter").first()


def incoming_data(**overrides):
    data = {
        "direction": "incoming",
        "doc_type": str(doc_type().pk),
        "summary": "Hisobot taqdim etish to‘g‘risida",
        "correspondent_name": "Ministry of Finance",
        "outgoing_number": "01-12/345",
        "outgoing_date": "2026-10-01",
    }
    data.update(overrides)
    return data
