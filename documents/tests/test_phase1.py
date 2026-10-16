import shutil
import tempfile
from datetime import date
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from documents.models import Document, DocumentRecipient
from documents.search import normalize
from documents.services.errors import ServiceError
from documents.services.numbering import allocate_number
from documents.services.registration import register_document
from documents.tests import factories as f
from documents.validators import validate_upload

TMP_ROOT = tempfile.mkdtemp(prefix="edo-test-")


def tearDownModule():
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


@override_settings(EDO_PRIVATE_ROOT=TMP_ROOT)
class DocumentTestCase(TestCase):
    def setUp(self):
        patcher = mock.patch("notifications.services.send_telegram_message", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.org, (self.main, self.north) = f.org_with_branches(branches=("Main", "North"))
        self.registrar = f.profile("registrar", self.org, self.main, registrar=True)
        self.member = f.profile("member", self.org, self.main)
        self.other = f.profile("other", self.org, self.north)
        self.org_admin = f.profile("director", self.org, role="organization_admin")
        other_org, (other_branch,) = f.org_with_branches(name="Other org")
        self.stranger = f.profile("stranger", other_org, other_branch, role="organization_admin")

    def register(self, user=None, **overrides):
        return register_document((user or self.registrar).user, f.incoming_data(**overrides), files=[f.pdf()])


class NumberingTests(DocumentTestCase):
    def test_numbers_grow_per_org_direction_and_year(self):
        first = allocate_number(self.org, "incoming", date(2026, 3, 1))
        second = allocate_number(self.org, "incoming", date(2026, 3, 2))
        internal = allocate_number(self.org, "internal", date(2026, 3, 2))
        next_year = allocate_number(self.org, "incoming", date(2027, 1, 2))
        other_org = allocate_number(self.stranger.organization, "incoming", date(2026, 3, 1))

        self.assertEqual((first[1], second[1]), (1, 2))
        self.assertEqual(first[2], "01/26")
        self.assertEqual(internal[1], 1)
        self.assertEqual(internal[2], "I-01/26")
        self.assertEqual(next_year[1], 1)
        self.assertEqual(other_org[1], 1)

    def test_registration_assigns_code_and_files(self):
        doc = self.register()
        self.assertEqual(doc.status, "registered")
        self.assertEqual(doc.execution_status, "awaiting_resolution")
        self.assertTrue(doc.reg_code.endswith(f"/{date.today().year % 100:02d}"))
        self.assertEqual(doc.files.count(), 1)
        self.assertEqual(doc.files.first().role, "main")
        self.assertEqual(doc.events.first().kind, "file_added")
        self.assertIn("ministry of finance", doc.search_text)


class ValidatorTests(DocumentTestCase):
    def test_disguised_executable_is_rejected(self):
        with self.assertRaises(ServiceError):
            validate_upload(SimpleUploadedFile("invoice.pdf", b"MZ\x90\x00 not a pdf"))

    def test_forbidden_extension_is_rejected(self):
        with self.assertRaises(ServiceError):
            validate_upload(SimpleUploadedFile("run.exe", b"MZ\x90\x00"))

    @override_settings(EDO_MAX_UPLOAD_MB=1)
    def test_too_large_is_rejected(self):
        with self.assertRaises(ServiceError):
            validate_upload(f.pdf(content=b"%PDF" + b"0" * (1024 * 1024 + 1)))

    def test_valid_pdf_passes(self):
        self.assertEqual(validate_upload(f.pdf()), "pdf")

    def test_member_cannot_register(self):
        with self.assertRaises(ServiceError) as ctx:
            self.register(user=self.member)
        self.assertEqual(ctx.exception.status, 403)


class PermissionTests(DocumentTestCase):
    def test_unrelated_member_gets_404_on_detail_and_file(self):
        doc = self.register()
        file_id = doc.files.first().pk
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/files/{file_id}/").status_code, 404)
        self.client.force_login(self.stranger.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)

    def test_recipient_superuser_and_org_admin_can_open(self):
        doc = self.register()
        DocumentRecipient.objects.create(document=doc, profile=self.other, purpose="info")
        for user in (self.other.user, self.org_admin.user, User.objects.create_superuser("root", "r@x.uz", "pw")):
            self.client.force_login(user)
            self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 200, user.username)
        response = self.client.get(f"/edo/documents/{doc.pk}/files/{doc.files.first().pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), f.PDF_BYTES)

    def test_registry_is_forbidden_for_members(self):
        self.client.force_login(self.member.user)
        self.assertEqual(self.client.get("/edo/registry/").status_code, 403)


class InboxTests(DocumentTestCase):
    def test_send_view_and_acknowledge(self):
        doc = self.register()
        self.client.force_login(self.registrar.user)
        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.post(f"/edo/api/documents/{doc.pk}/send/", {"profiles": [self.member.pk, self.other.pk]})
        again = self.client.post(f"/edo/api/documents/{doc.pk}/send/", {"profiles": [self.member.pk]})
        self.assertEqual(first.json()["count"], 2)
        self.assertEqual(again.json()["count"], 0)
        self.assertEqual(self.member.notifications.filter(kind="document").count(), 1)

        self.client.force_login(self.member.user)
        counts = self.client.get("/edo/api/documents/?box=incoming").json()["tab_counts"]
        self.assertEqual((counts["all"], counts["unseen"], counts["info"]), (1, 1, 1))

        self.client.get(f"/edo/documents/{doc.pk}/")
        self.assertEqual(self.client.get("/edo/api/documents/?box=incoming").json()["tab_counts"]["unseen"], 0)

        self.client.post(f"/edo/api/documents/{doc.pk}/acknowledge/")
        self.assertEqual(self.client.get("/edo/api/documents/?box=incoming").json()["tab_counts"]["acknowledged"], 1)

    def test_tab_counts_match_lists_and_search(self):
        self.register(summary="Moliya hisoboti")
        self.register(summary="Отчёт по кадрам", direction="internal", correspondent_name="")
        cancelled = self.register(summary="Old")
        cancelled.status = "cancelled"
        cancelled.save()
        self.client.force_login(self.registrar.user)
        counts = self.client.get("/edo/api/documents/?box=registry").json()["tab_counts"]
        for tab, expected in counts.items():
            listed = self.client.get(f"/edo/api/documents/?box=registry&tab={tab}&per_page=50").json()
            self.assertEqual(listed["pagination"]["total_items"], expected, tab)
        found = self.client.get("/edo/api/documents/?box=registry&q=ОТЧЁТ").json()
        self.assertEqual([i["summary"] for i in found["items"]], ["Отчёт по кадрам"])

    def test_branch_registrar_sees_only_own_branch_in_registry(self):
        self.register()
        north_registrar = f.profile("north_reg", self.org, self.north, registrar=True)
        self.client.force_login(north_registrar.user)
        self.assertEqual(self.client.get("/edo/api/documents/?box=registry").json()["pagination"]["total_items"], 0)
        self.client.force_login(self.org_admin.user)
        self.assertEqual(self.client.get("/edo/api/documents/?box=registry").json()["pagination"]["total_items"], 1)


class SearchNormalizeTests(TestCase):
    def test_cyrillic_and_case(self):
        self.assertEqual(normalize("ОТЧЁТ  Ўзбек"), "otchyot ozbek")
        self.assertEqual(normalize("O‘zbek"), "ozbek")
