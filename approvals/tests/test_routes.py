import json

from django.test import override_settings

from approvals.models import ApprovalStep, Signature
from approvals.services import create_draft, set_route, start_route
from approvals.signing import get_backend
from documents.models import Document, DocumentRecipient, EdoCapability
from documents.tests import factories as f
from documents.tests.test_phase1 import DocumentTestCase
from organizations.models import Branch, Organization


class RouteTests(DocumentTestCase):
    def setUp(self):
        super().setUp()
        self.author = f.profile("author", self.org, self.main)
        self.lawyer = f.profile("lawyer", self.org, self.main)
        self.finance = f.profile("finance", self.org, self.north)
        self.boss = f.profile("boss", self.org, self.main)
        EdoCapability.objects.create(profile=self.boss, can_sign=True)
        self.partner = Organization.objects.create(name="Partner")
        self.partner_branch = Branch.objects.create(organization=self.partner, name="HQ")
        self.partner_registrar = f.profile("p_reg", self.partner, self.partner_branch, registrar=True)

    def draft(self, direction="outgoing", **extra):
        data = {"direction": direction, "doc_type": str(f.doc_type().pk), "summary": "Javob xati", **extra}
        if direction == "outgoing" and "target_organization" not in extra and "correspondent_name" not in extra:
            data["correspondent_name"] = "Ministry"
        return create_draft(self.author.user, data, files=[f.pdf()])

    def route(self, doc, steps, deliveries=()):
        return set_route(self.author.user, doc, steps, deliveries)

    def api(self, user, doc, action, **data):
        self.client.force_login(user)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f"/edo/api/documents/{doc.pk}/{action}/", data)

    def test_sequential_and_parallel_groups_then_signing(self):
        doc = self.draft()
        self.route(doc, [
            {"profile": self.lawyer.pk, "order": 1},
            {"profile": self.finance.pk, "order": 2},
            {"profile": self.registrar.pk, "order": 2},
            {"profile": self.boss.pk, "kind": "sign"},
        ])
        start_route(self.author.user, doc)
        pending = lambda: set(ApprovalStep.objects.filter(route__document=doc, status="pending").values_list("profile_id", flat=True))
        self.assertEqual(pending(), {self.lawyer.pk})

        # a waiting approver cannot see the document yet
        self.client.force_login(self.finance.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)

        self.assertEqual(self.api(self.lawyer.user, doc, "decide", decision="approved").status_code, 200)
        self.assertEqual(pending(), {self.finance.pk, self.registrar.pk})
        self.api(self.finance.user, doc, "decide", decision="approved")
        self.assertEqual(pending(), {self.registrar.pk})  # parallel group waits for everyone
        self.api(self.registrar.user, doc, "decide", decision="approved_with_remarks", comment="Fix the date")
        doc.refresh_from_db()
        self.assertEqual((doc.status, pending()), ("on_signing", {self.boss.pk}))

        wrong = self.api(self.boss.user, doc, "sign", password="nope")
        self.assertEqual(wrong.status_code, 403)
        ok = self.api(self.boss.user, doc, "sign", password="pass-12345")
        self.assertEqual(ok.status_code, 200, ok.content)
        doc.refresh_from_db()
        self.assertEqual(doc.status, "sent")
        self.assertTrue(doc.reg_code)
        self.assertEqual(doc.approval_route.status, "partially_approved")
        signature = Signature.objects.get(document=doc)
        self.assertFalse(signature.is_legal)
        self.assertTrue(get_backend().verify(signature))

    def test_strict_rejection_returns_to_draft(self):
        doc = self.draft()
        self.route(doc, [{"profile": self.lawyer.pk, "is_strict": True}, {"profile": self.boss.pk, "kind": "sign"}])
        start_route(self.author.user, doc)
        self.assertEqual(self.api(self.lawyer.user, doc, "decide", decision="rejected").status_code, 400)  # needs comment
        self.api(self.lawyer.user, doc, "decide", decision="rejected", comment="Wrong addressee")
        doc.refresh_from_db()
        self.assertEqual((doc.status, doc.approval_route.status), ("draft", "rejected"))
        self.assertFalse(doc.files.filter(is_locked=True).exists())
        # can be restarted after fixing
        start_route(self.author.user, doc)
        doc.refresh_from_db()
        self.assertEqual(doc.status, "on_approval")
        self.assertEqual(doc.approval_route.round, 2)

    def test_non_strict_rejection_continues(self):
        doc = self.draft()
        self.route(doc, [{"profile": self.lawyer.pk}, {"profile": self.boss.pk, "kind": "sign"}])
        start_route(self.author.user, doc)
        self.api(self.lawyer.user, doc, "decide", decision="rejected", comment="Not my area")
        doc.refresh_from_db()
        self.assertEqual(doc.status, "on_signing")

    def test_refuse_signing_returns_to_draft(self):
        doc = self.draft()
        self.route(doc, [{"profile": self.boss.pk, "kind": "sign"}])
        start_route(self.author.user, doc)
        self.assertEqual(self.api(self.boss.user, doc, "refuse-sign").status_code, 400)
        response = self.api(self.boss.user, doc, "refuse-sign", comment="Wrong figures")
        self.assertEqual(response.status_code, 200, response.content)
        doc.refresh_from_db()
        self.assertEqual((doc.status, doc.approval_route.status), ("draft", "rejected"))
        event = doc.events.filter(kind="rejected").last()
        self.assertEqual(event.payload["step_kind"], "sign")

    def test_signer_needs_signing_right_and_route_needs_signer(self):
        doc = self.draft()
        from documents.services.errors import ServiceError
        with self.assertRaises(ServiceError):
            self.route(doc, [{"profile": self.lawyer.pk, "kind": "sign"}])
        with self.assertRaises(ServiceError):
            self.route(doc, [{"profile": self.lawyer.pk}])

    def test_number_only_after_signature_and_files_locked(self):
        doc = self.draft()
        self.route(doc, [{"profile": self.boss.pk, "kind": "sign"}])
        start_route(self.author.user, doc)
        doc.refresh_from_db()
        self.assertEqual((doc.status, doc.reg_code), ("on_signing", ""))
        self.client.force_login(self.author.user)
        response = self.client.post(f"/edo/api/documents/{doc.pk}/files/", {"files": [f.pdf("v2.pdf")]})
        self.assertEqual(response.status_code, 400)

    def test_internal_document_is_delivered_to_planned_recipients(self):
        doc = self.draft(direction="internal")
        self.route(doc, [{"profile": self.boss.pk, "kind": "sign"}], [{"profile": self.member.pk, "purpose": "execution"}])
        start_route(self.author.user, doc)
        self.api(self.boss.user, doc, "sign", password="pass-12345")
        doc.refresh_from_db()
        self.assertEqual(doc.status, "registered")
        self.assertTrue(doc.reg_code.startswith("I-"))
        self.assertTrue(DocumentRecipient.objects.filter(document=doc, profile=self.member, purpose="execution").exists())

    def test_outgoing_to_organization_in_system_arrives_as_draft(self):
        doc = self.draft(target_organization=str(self.partner.pk))
        self.route(doc, [{"profile": self.boss.pk, "kind": "sign"}])
        start_route(self.author.user, doc)
        self.api(self.boss.user, doc, "sign", password="pass-12345")
        copy = Document.objects.get(source_document=doc)
        self.assertEqual((copy.organization, copy.status, copy.direction), (self.partner, "draft", "incoming"))
        self.assertEqual(copy.files.count(), 1)

        self.client.force_login(self.partner_registrar.user)
        awaiting = self.client.get("/edo/api/documents/?box=awaiting").json()
        self.assertEqual(awaiting["pagination"]["total_items"], 1)
        response = self.api(self.partner_registrar.user, copy, "accept-arrival")
        self.assertEqual(response.status_code, 200, response.content)
        copy.refresh_from_db()
        doc.refresh_from_db()
        self.assertEqual((copy.status, copy.execution_status), ("registered", "awaiting_resolution"))
        self.assertEqual(copy.outgoing_number, doc.reg_code)

    def test_draft_create_endpoint_and_boxes(self):
        self.client.force_login(self.author.user)
        response = self.client.post("/edo/api/drafts/create/", {
            "direction": "outgoing", "doc_type": f.doc_type().pk, "summary": "Letter", "correspondent_name": "Bank",
            "files": [f.pdf()], "start": "1",
            "steps": json.dumps([{"profile": self.lawyer.pk, "order": 1}, {"profile": self.boss.pk, "kind": "sign"}]),
        })
        self.assertEqual(response.status_code, 200, response.content)
        outgoing = self.client.get("/edo/api/documents/?box=outgoing").json()
        self.assertEqual(outgoing["tab_counts"]["on_approval"], 1)
        self.client.force_login(self.lawyer.user)
        approvals = self.client.get("/edo/api/documents/?box=approvals").json()
        self.assertEqual(approvals["tab_counts"]["pending"], 1)
        for tab, expected in approvals["tab_counts"].items():
            listed = self.client.get(f"/edo/api/documents/?box=approvals&tab={tab}").json()
            self.assertEqual(listed["pagination"]["total_items"], expected, tab)

    def test_other_registrars_do_not_see_drafts(self):
        doc = self.draft()
        self.client.force_login(self.registrar.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)
        self.client.force_login(self.org_admin.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 404)
        self.client.force_login(self.author.user)
        self.assertEqual(self.client.get(f"/edo/documents/{doc.pk}/").status_code, 200)


@override_settings(EDO_SIGNATURE_BACKEND="approvals.signing.stub.StubPasswordBackend")
class BackendLoadingTests(DocumentTestCase):
    def test_backend_comes_from_settings(self):
        backend = get_backend()
        self.assertEqual(backend.name, "stub-password")
        self.assertFalse(backend.is_legal)
