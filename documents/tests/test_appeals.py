from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from documents.models import Document, DocumentEvent
from documents.services.appeals import register_appeal
from documents.services.errors import ServiceError
from documents.services.resolutions import create_resolution
from documents.tests import factories as f
from documents.tests.test_phase1 import DocumentTestCase

APPEAL = {
    "applicant_full_name": "Karimov Anvar",
    "applicant_pin": "3120 1199 0012 34",
    "phone": "+998 90 123 45 67",
    "summary": "Ko‘cha yoritilishi haqida",
    "appeal_type": "complaint",
    "channel": "portal",
}


class AppealTests(DocumentTestCase):
    def setUp(self):
        super().setUp()
        self.head = f.profile("head", self.org, self.main, head=True)

    def appeal(self, **overrides):
        return register_appeal(self.registrar.user, {**APPEAL, **overrides}, files=[f.pdf()])

    @override_settings(EDO_APPEAL_DUE_DAYS=15)
    def test_registration_sets_journal_and_legal_deadline(self):
        doc = self.appeal()
        self.assertEqual(doc.direction, "appeal")
        self.assertTrue(doc.reg_code.startswith("M-"))
        self.assertEqual(doc.appeal.legal_due_date, timezone.localdate() + timedelta(days=15))
        self.assertEqual(doc.control_due_date, doc.appeal.legal_due_date)
        self.assertEqual(doc.appeal.applicant_pin, "31201199001234")
        self.assertEqual(doc.appeal.masked_pin, "••••••••••1234")

    def test_validation(self):
        with self.assertRaises(ServiceError):
            self.appeal(applicant_pin="123")
        with self.assertRaises(ServiceError):
            self.appeal(applicant_full_name="")
        with self.assertRaises(ServiceError):
            register_appeal(self.member.user, APPEAL, files=[f.pdf()])

    def test_resolution_defaults_to_legal_deadline(self):
        doc = self.appeal()
        resolution = create_resolution(self.head.user, doc, text="Javob bering", responsible_id=self.member.pk)
        self.assertEqual(resolution.task.due_date, doc.appeal.legal_due_date)
        doc.refresh_from_db()
        self.assertEqual(doc.execution_status, "in_progress")

    def test_list_masks_pin_and_due_tabs_match(self):
        doc = self.appeal()
        Document.objects.filter(pk=doc.pk).update(control_due_date=timezone.localdate() + timedelta(days=2))
        self.client.force_login(self.registrar.user)
        data = self.client.get("/edo/api/documents/?box=appeals").json()
        self.assertEqual(data["items"][0]["applicant_pin"], "••••••••••1234")
        self.assertNotIn("31201199001234", str(data))
        self.assertEqual(data["tab_counts"]["due_2"], 1)
        for tab, expected in data["tab_counts"].items():
            listed = self.client.get(f"/edo/api/documents/?box=appeals&tab={tab}").json()
            self.assertEqual(listed["pagination"]["total_items"], expected, tab)

    def test_card_view_is_logged_once_per_day(self):
        doc = self.appeal()
        self.client.force_login(self.registrar.user)
        self.client.get(f"/edo/documents/{doc.pk}/")
        self.client.get(f"/edo/documents/{doc.pk}/")
        self.assertEqual(DocumentEvent.objects.filter(document=doc, kind="personal_data_viewed").count(), 1)

    def test_member_without_access_gets_404(self):
        doc = self.appeal()
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)
