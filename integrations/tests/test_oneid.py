from django.test import TestCase, override_settings

from documents.tests import factories as f

PIN = "31201199001234"


class OneIDStubTests(TestCase):
    def setUp(self):
        org, (branch,) = f.org_with_branches()
        self.member = f.profile("member", org, branch)
        self.member.pin = int(PIN)
        self.member.save()

    @override_settings(DEBUG=True, ONEID_ENABLED=False)
    def test_disabled_by_default(self):
        self.assertEqual(self.client.get("/auth/oneid/").status_code, 404)
        self.assertNotContains(self.client.get("/login/"), "/auth/oneid/")

    @override_settings(DEBUG=False, ONEID_ENABLED=True)
    def test_stub_never_works_without_debug(self):
        self.assertEqual(self.client.get("/auth/oneid/").status_code, 404)
        self.assertEqual(self.client.post("/auth/oneid/", {"pin": PIN}).status_code, 404)

    @override_settings(DEBUG=True, ONEID_ENABLED=True)
    def test_stub_logs_in_by_pin(self):
        self.assertContains(self.client.get("/login/"), "/auth/oneid/")
        response = self.client.post("/auth/oneid/", {"pin": PIN})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.member.user.pk)

    @override_settings(DEBUG=True, ONEID_ENABLED=True)
    def test_unknown_pin_and_inactive_user_are_refused(self):
        response = self.client.post("/auth/oneid/", {"pin": "00000000000000"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        # inactive users are refused even with a matching PINFL
        self.member.user.is_active = False
        self.member.user.save()
        self.client.post("/auth/oneid/", {"pin": PIN})
        self.assertNotIn("_auth_user_id", self.client.session)
