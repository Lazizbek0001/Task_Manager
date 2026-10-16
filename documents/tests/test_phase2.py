from datetime import timedelta

from django.utils import timezone

from documents.models import Document, DocumentRecipient, Resolution
from documents.services.errors import ServiceError
from documents.services.resolutions import (
    accept_execution, create_resolution, retake_under_control, return_for_rework,
)
from documents.tests import factories as f
from documents.tests.test_phase1 import DocumentTestCase
from home.models import CoinTransaction
from taskapp.models import TaskAssignment


class ResolutionTests(DocumentTestCase):
    def setUp(self):
        super().setUp()
        self.head = f.profile("head", self.org, self.main, head=True)
        self.doc = self.register()
        self.due = timezone.localdate() + timedelta(days=5)

    def resolve(self, **kwargs):
        params = dict(text="Prepare an answer", responsible_id=self.member.pk,
                      co_executor_ids=[self.other.pk], due_date=self.due)
        params.update(kwargs)
        return create_resolution(self.head.user, self.doc, **params)

    def submit(self, resolution, profile):
        assignment = TaskAssignment.objects.get(task=resolution.task, profile=profile)
        assignment.mark_done()

    def test_resolution_creates_one_task_with_assignments_and_inbox(self):
        with self.captureOnCommitCallbacks(execute=True):
            resolution = self.resolve(info_ids=[self.registrar.pk])
        task = resolution.task
        self.assertEqual(task.task_leader, self.member)
        self.assertIsNone(task.branch)  # executors from two branches
        self.assertEqual(set(task.assignments.values_list("profile_id", flat=True)), {self.member.pk, self.other.pk})
        purposes = dict(DocumentRecipient.objects.filter(document=self.doc).values_list("profile_id", "purpose"))
        self.assertEqual(purposes[self.member.pk], "execution")
        self.assertEqual(purposes[self.other.pk], "co_execution")
        self.assertEqual(purposes[self.registrar.pk], "info")
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.execution_status, "in_progress")
        self.assertEqual(self.doc.control_due_date, self.due)
        self.assertEqual(self.member.notifications.filter(kind="document").count(), 1)

    def test_member_cannot_write_resolution(self):
        with self.assertRaises(ServiceError):
            create_resolution(self.member.user, self.doc, text="x", responsible_id=self.member.pk)

    def test_submit_accept_awards_coins_and_completes(self):
        resolution = self.resolve()
        self.submit(resolution, self.member)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.execution_status, "on_review")

        with self.captureOnCommitCallbacks(execute=True):
            accept_execution(self.head.user, Resolution.objects.get(pk=resolution.pk))
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.execution_status, "completed")
        self.assertIsNone(self.doc.control_due_date)
        self.assertTrue(CoinTransaction.objects.filter(profile=self.member, reason="Task completed as leader").exists())

    def test_late_completion_is_marked(self):
        resolution = self.resolve()
        task = resolution.task
        task.due_date = timezone.localdate() - timedelta(days=2)
        task.save()
        self.submit(resolution, self.member)
        accept_execution(self.head.user, Resolution.objects.get(pk=resolution.pk))
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.execution_status, "completed_late")

    def test_return_for_rework_and_resubmit(self):
        resolution = self.resolve()
        self.submit(resolution, self.member)
        with self.captureOnCommitCallbacks(execute=True):
            return_for_rework(self.head.user, Resolution.objects.get(pk=resolution.pk), "Add the figures")
        resolution.refresh_from_db()
        self.doc.refresh_from_db()
        self.assertEqual((resolution.status, resolution.rework_count), ("rework", 1))
        self.assertEqual(self.doc.execution_status, "rework")

        self.submit(resolution, self.member)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.execution_status, "on_review")

    def test_reject_on_old_task_page_marks_document_rework(self):
        resolution = self.resolve()
        self.submit(resolution, self.member)
        branch_admin = f.profile("badmin", self.org, None, role="branch_admin")
        self.client.force_login(branch_admin.user)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(f"/task/{resolution.task.pk}/reject-review/", {"comment": "Redo"})
        self.assertEqual(response.status_code, 200)
        resolution.refresh_from_db()
        self.doc.refresh_from_db()
        self.assertEqual((resolution.status, resolution.rework_count), ("rework", 1))
        self.assertEqual(self.doc.execution_status, "rework")

    def test_retake_under_control(self):
        resolution = self.resolve()
        self.submit(resolution, self.member)
        accept_execution(self.head.user, Resolution.objects.get(pk=resolution.pk))
        new_due = timezone.localdate() + timedelta(days=9)
        retake_under_control(self.head.user, Resolution.objects.get(pk=resolution.pk), new_due.isoformat(), "Again")
        resolution.refresh_from_db()
        self.doc.refresh_from_db()
        self.assertEqual((resolution.status, resolution.retaken_count), ("active", 1))
        self.assertEqual(self.doc.execution_status, "in_progress")
        self.assertEqual(self.doc.control_due_date, new_due)

    def test_overdue_tab_and_control_box(self):
        resolution = self.resolve()
        Document.objects.filter(pk=self.doc.pk)  # noqa
        task = resolution.task
        task.due_date = timezone.localdate() - timedelta(days=1)
        task.save()
        self.client.force_login(self.member.user)
        counts = self.client.get("/edo/api/documents/?box=incoming").json()["tab_counts"]
        self.assertEqual((counts["overdue"], counts["execution"], counts["in_progress"]), (1, 1, 1))
        self.client.force_login(self.head.user)
        control = self.client.get("/edo/api/documents/?box=control").json()
        self.assertEqual(control["tab_counts"]["overdue"], 1)
        for tab, expected in control["tab_counts"].items():
            listed = self.client.get(f"/edo/api/documents/?box=control&tab={tab}").json()
            self.assertEqual(listed["pagination"]["total_items"], expected, tab)

    def test_delegation_creates_child_resolution(self):
        resolution = self.resolve()
        helper = f.profile("helper", self.org, self.main)
        child = create_resolution(self.member.user, self.doc, text="Collect data", responsible_id=helper.pk,
                                  due_date=self.due, parent=resolution)
        self.assertEqual(child.parent, resolution)
        self.assertEqual(child.task.task_leader, helper)
        with self.assertRaises(ServiceError):
            create_resolution(self.other.user, self.doc, text="x", responsible_id=helper.pk, parent=resolution)
