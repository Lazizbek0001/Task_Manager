from chat.models import Conversation
from documents.tests import factories as f
from documents.tests.test_phase1 import DocumentTestCase
from notifications.models import Notification


class ChatTests(DocumentTestCase):
    def start(self, user, other):
        self.client.force_login(user.user)
        return self.client.post("/chat/api/conversations/direct/", {"profile": other.pk}).json()["id"]

    def send(self, user, cid, **data):
        self.client.force_login(user.user)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f"/chat/api/conversations/{cid}/messages/", data)

    def test_direct_chat_is_unique_and_unread_counts(self):
        cid = self.start(self.member, self.other)
        self.assertEqual(self.start(self.other, self.member), cid)
        self.assertEqual(Conversation.objects.count(), 1)

        self.send(self.member, cid, body="Salom")
        self.send(self.member, cid, body="Hujjat tayyormi?")
        # only the first unread message is notified
        self.assertEqual(Notification.objects.filter(profile=self.other, kind="chat").count(), 1)

        self.client.force_login(self.other.user)
        listing = self.client.get("/chat/api/conversations/").json()
        self.assertEqual((listing["unread_total"], listing["conversations"][0]["unread"]), (2, 2))
        self.assertEqual(listing["conversations"][0]["title"], self.member.full_name)

        page = self.client.get(f"/chat/api/conversations/{cid}/messages/").json()
        self.assertEqual([m["body"] for m in page["messages"]], ["Salom", "Hujjat tayyormi?"])
        self.assertEqual(self.client.get("/chat/api/unread/").json()["unread_total"], 0)

        last_id = page["messages"][-1]["id"]
        self.send(self.member, cid, body="?")
        self.client.force_login(self.other.user)
        polled = self.client.get(f"/chat/api/conversations/{cid}/messages/?after={last_id}").json()
        self.assertEqual([m["body"] for m in polled["messages"]], ["?"])

    def test_outsider_cannot_read_or_post(self):
        cid = self.start(self.member, self.other)
        self.client.force_login(self.registrar.user)
        self.assertEqual(self.client.get(f"/chat/api/conversations/{cid}/messages/").status_code, 404)
        self.assertEqual(self.send(self.registrar, cid, body="hi").status_code, 404)

    def test_files_are_validated_and_private(self):
        cid = self.start(self.member, self.other)
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad = self.send(self.member, cid, file=SimpleUploadedFile("x.pdf", b"MZ\x90"))
        self.assertEqual(bad.status_code, 400)
        good = self.send(self.member, cid, file=f.pdf("plan.pdf"))
        url = good.json()["message"]["file"]["url"]
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.registrar.user)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_people_search(self):
        self.client.force_login(self.member.user)
        found = self.client.get("/chat/api/people/?q=oth").json()["people"]
        self.assertIn(self.other.pk, [p["id"] for p in found])
        self.assertNotIn(self.member.pk, [p["id"] for p in found])
        self.assertEqual(self.client.get("/chat/api/people/?q=o").json()["people"], [])
