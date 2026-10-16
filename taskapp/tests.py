from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from home.models import CoinTransaction
from organizations.models import Branch, Organization
from profiles.models import Profile
from taskapp.models import Task, TaskAssignment, TaskComment
from taskapp.signals import task_completed, task_review_rejected


def make_profile(username, org, branch=None, role="member"):
    return Profile.objects.create(
        user=User.objects.create_user(username=username, password="pass-12345"),
        name=username.title(), organization=org, branch=branch, role=role,
    )


@mock.patch("notifications.services.send_telegram_message", return_value=None)
class TaskReviewTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Org")
        self.branch = Branch.objects.create(organization=self.org, name="Main")
        self.admin = make_profile("boss", self.org, self.branch, role="branch_admin")
        self.leader = make_profile("leader", self.org, self.branch)
        self.member = make_profile("member", self.org, self.branch)
        self.task = Task.objects.create(
            organization=self.org, branch=self.branch, title="Report", status="review",
            task_leader=self.leader, created_by=self.admin,
        )
        TaskAssignment.objects.create(task=self.task, profile=self.member, status="done")
        self.client.force_login(self.admin.user)

    def test_complete_awards_coins_once_and_fires_signal(self, _telegram):
        received = []
        handler = lambda **kwargs: received.append(kwargs["task"].pk)
        task_completed.connect(handler)
        try:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(f"/task/{self.task.pk}/complete/")
        finally:
            task_completed.disconnect(handler)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["awarded"], {"leader": True, "assignees": 1})
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "completed")
        self.assertEqual(received, [self.task.pk])
        self.assertEqual(CoinTransaction.objects.filter(transaction_type="earn").count(), 2)

        second = self.client.post(f"/task/{self.task.pk}/complete/")
        self.assertEqual(second.status_code, 400)
        self.assertEqual(CoinTransaction.objects.filter(transaction_type="earn").count(), 2)

    def test_reject_reverts_assignments_and_comments(self, _telegram):
        received = []
        handler = lambda **kwargs: received.append(kwargs["task"].pk)
        task_review_rejected.connect(handler)
        try:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(f"/task/{self.task.pk}/reject-review/", {"comment": "Add numbers"})
        finally:
            task_review_rejected.disconnect(handler)

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(TaskAssignment.objects.get(task=self.task).status, "in_progress")
        comment = TaskComment.objects.get(task=self.task)
        self.assertTrue(comment.by_admin)
        self.assertTrue(comment.body.startswith("Review rejected by admin"))
        self.assertEqual(received, [self.task.pk])

    def test_reject_requires_comment(self, _telegram):
        response = self.client.post(f"/task/{self.task.pk}/reject-review/", {"comment": "  "})
        self.assertEqual(response.status_code, 400)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "review")

    def test_member_cannot_complete(self, _telegram):
        self.client.force_login(self.member.user)
        response = self.client.post(f"/task/{self.task.pk}/complete/")
        self.assertEqual(response.status_code, 403)


class RoleManagementTests(TestCase):
    def test_user_without_profile_has_no_access(self):
        from django.test import RequestFactory
        from home.helpers import role_management

        request = RequestFactory().get("/")
        request.user = User.objects.create_user("ghost")
        self.assertEqual(role_management(request), (False, False))
