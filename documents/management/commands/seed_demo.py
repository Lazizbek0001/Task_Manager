"""Fill the database with fictional demo data to try the document flow.

    python manage.py seed_demo           # create (skips if demo data exists)
    python manage.py seed_demo --reset   # delete demo data and create it again

All demo users share one random password, written to .dev-credentials.txt
(git-ignored). Organizations are fictional and marked "(demo)".
"""
import secrets
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from approvals.services import create_draft, decide, set_route, sign, start_route
from chat.services import get_or_create_direct, send_message
from documents.models import Document, DocumentType, EdoCapability, Hashtag
from documents.services.appeals import register_appeal
from documents.services.distribution import acknowledge, send_document
from documents.services.registration import register_document
from documents.services.resolutions import accept_execution, create_resolution, return_for_rework
from organizations.models import Branch, Organization
from profiles.models import Profile
from taskapp.models import Task, TaskAssignment

ORG_NAME = "Raqamli xizmatlar agentligi (demo)"
PARTNER_NAME = "Hamkor tashkilot (demo)"
USER_PREFIX = "demo_"
CREDENTIALS_FILE = Path(settings.BASE_DIR) / ".dev-credentials.txt"
CREDENTIALS_MARK = "# --- demo users (seed_demo) ---"

PEOPLE = [
    # username, name, surname, role, branch, capabilities
    ("director", "Botir", "Karimov", "organization_admin", None, {"is_head": True, "can_sign": True, "is_controller": True}),
    ("registrar", "Dilfuza", "Rahimova", "member", "main", {"is_registrar": True}),
    ("head", "Jamshid", "Toshpulatov", "branch_admin", "main", {"is_head": True, "is_controller": True, "can_sign": True}),
    ("lawyer", "Nodira", "Saidova", "member", "main", {}),
    ("finance", "Sardor", "Aliyev", "member", "north", {}),
    ("executor", "Aziza", "Yusupova", "member", "main", {}),
    ("executor2", "Bekzod", "Tursunov", "member", "north", {}),
    ("signer", "Ulug‘bek", "Qodirov", "member", "main", {"can_sign": True}),
]


def pdf(name, title):
    body = (
        "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        "2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        "/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
        f"4 0 obj<</Length {len(title) + 40}>>stream\nBT /F1 18 Tf 60 760 Td ({title}) Tj ET\nendstream endobj\n"
        "5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
    )
    return SimpleUploadedFile(name, body.encode("latin-1", "replace"), content_type="application/pdf")


class Command(BaseCommand):
    help = "Create fictional demo organizations, employees and documents."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first.")

    def handle(self, *args, **options):
        if options["reset"]:
            self.reset()
        elif Organization.objects.filter(name=ORG_NAME).exists():
            self.stdout.write(self.style.WARNING("Demo data already exists. Use --reset to recreate it."))
            return

        password = secrets.token_urlsafe(10)
        with transaction.atomic():
            self.build(password)
        self.save_credentials(password)
        self.stdout.write(self.style.SUCCESS(
            f"Demo data created. Logins: {', '.join(USER_PREFIX + p[0] for p in PEOPLE)}, {USER_PREFIX}partner. "
            f"Password: see {CREDENTIALS_FILE.name}."
        ))

    # ------------------------------------------------------------------ helpers

    def reset(self):
        from approvals.models import Signature
        from chat.models import Conversation

        orgs = Organization.objects.filter(name__in=[ORG_NAME, PARTNER_NAME])
        Signature.objects.filter(document__organization__in=orgs).delete()
        Conversation.objects.filter(members__profile__user__username__startswith=USER_PREFIX).delete()
        Task.objects.filter(organization__in=orgs).delete()
        Document.objects.filter(organization__in=orgs).delete()
        users = User.objects.filter(username__startswith=USER_PREFIX)
        Profile.objects.filter(user__in=users).delete()
        users.delete()
        orgs.delete()
        self.stdout.write("Old demo data removed.")

    def save_credentials(self, password):
        text = CREDENTIALS_FILE.read_text(encoding="utf-8") if CREDENTIALS_FILE.exists() else ""
        text = text.split(CREDENTIALS_MARK)[0].rstrip()
        lines = [CREDENTIALS_MARK, "All demo users share this password:", f"password: {password}", "users:"]
        lines += [f"  {USER_PREFIX}{p[0]} — {p[1]} {p[2]}" for p in PEOPLE] + [f"  {USER_PREFIX}partner — partner registrar"]
        CREDENTIALS_FILE.write_text((text + "\n\n" if text else "") + "\n".join(lines) + "\n", encoding="utf-8")

    def make_user(self, username, password, org, branch, role, name, surname, caps):
        user = User.objects.create_user(username=USER_PREFIX + username, password=password)
        profile = Profile.objects.create(user=user, name=name, surname=surname, organization=org, branch=branch, role=role)
        if caps:
            EdoCapability.objects.create(profile=profile, **caps)
        return profile

    def shift_deadline(self, resolution, days):
        """Move a resolution's task deadline relative to today (for overdue/late examples)."""
        Task.objects.filter(pk=resolution.task_id).update(due_date=timezone.localdate() + timedelta(days=days))
        resolution.task.refresh_from_db()
        resolution.task.save()  # triggers document recompute

    # ------------------------------------------------------------------ data

    def build(self, password):
        org = Organization.objects.create(name=ORG_NAME, description="Demo data for trying the system.")
        main = Branch.objects.create(organization=org, name="Markaziy apparat")
        north = Branch.objects.create(organization=org, name="Shimoliy filial")
        partner = Organization.objects.create(name=PARTNER_NAME, description="Demo partner organization.")
        partner_hq = Branch.objects.create(organization=partner, name="Bosh ofis")
        branches = {"main": main, "north": north, None: None}

        p = {
            username: self.make_user(username, password, org, branches[branch], role, name, surname, caps)
            for username, name, surname, role, branch, caps in PEOPLE
        }
        partner_reg = self.make_user("partner", password, partner, partner_hq, "member", "Malika", "Ergasheva",
                                     {"is_registrar": True})

        letter = DocumentType.objects.get(organization__isnull=True, code="letter")
        urgent = Hashtag.objects.filter(organization__isnull=True, name="Shoshilinch").first()
        reg = p["registrar"].user
        today = timezone.localdate()

        def incoming(summary, sender, number, tags=()):
            return register_document(reg, {
                "direction": "incoming", "doc_type": str(letter.pk), "summary": summary,
                "correspondent_name": sender, "outgoing_number": number,
                "outgoing_date": (today - timedelta(days=3)).isoformat(), "signed_by_text": "Mas’ul rahbar",
            }, files=[pdf("xat.pdf", summary[:60])], hashtag_ids=[t.pk for t in tags])

        # 1. Awaiting a resolution, sent to the head.
        d1 = incoming("2026-yil 4-chorak ish rejasini taqdim etish to‘g‘risida", "Raqamli texnologiyalar vazirligi (demo)",
                      "02-15/1117", [urgent] if urgent else [])
        send_document(reg, d1, [p["head"].pk, p["director"].pk], purpose="execution")

        # 2. In progress with a co-executor.
        d2 = incoming("Axborot xavfsizligi bo‘yicha ko‘rsatmalarni ijro etish", "Kiberxavfsizlik markazi (demo)", "07/442")
        send_document(reg, d2, [p["head"].pk], purpose="execution")
        create_resolution(p["head"].user, d2, text="Ko‘rsatmalarni o‘rganib, 5 kun ichida hisobot tayyorlang.",
                          responsible_id=p["executor"].pk, co_executor_ids=[p["executor2"].pk],
                          due_date=today + timedelta(days=5), info_ids=[p["lawyer"].pk])

        # 3. Submitted, waiting for the controller's acceptance.
        d3 = incoming("Xodimlar malakasini oshirish rejasi haqida", "Ta’lim markazi (demo)", "11-3/89")
        r3 = create_resolution(p["head"].user, d3, text="Reja loyihasini tayyorlang.",
                               responsible_id=p["executor"].pk, due_date=today + timedelta(days=2))
        TaskAssignment.objects.get(task=r3.task, profile=p["executor"]).mark_done()

        # 4. Overdue.
        d4 = incoming("Shartnoma loyihasini kelishish to‘g‘risida", "Hamkor bank (demo)", "BK-2026/315")
        r4 = create_resolution(p["director"].user, d4, text="Shartnomani huquqiy ekspertizadan o‘tkazing.",
                               responsible_id=p["lawyer"].pk, due_date=today + timedelta(days=1))
        self.shift_deadline(r4, -2)

        # 5. Completed on time, and 6. completed late.
        d5 = incoming("Statistik hisobotni yuborish haqida", "Statistika qo‘mitasi (demo)", "ST-12/05")
        r5 = create_resolution(p["head"].user, d5, text="Hisobotni tayyorlab yuboring.",
                               responsible_id=p["finance"].pk, due_date=today + timedelta(days=3))
        TaskAssignment.objects.get(task=r5.task, profile=p["finance"]).mark_done()
        accept_execution(p["head"].user, r5.__class__.objects.get(pk=r5.pk))

        d6 = incoming("Inventarizatsiya natijalari bo‘yicha", "Moliya vazirligi (demo)", "MF-01/778")
        r6 = create_resolution(p["head"].user, d6, text="Natijalar bo‘yicha xulosa bering.",
                               responsible_id=p["executor2"].pk, due_date=today + timedelta(days=1))
        self.shift_deadline(r6, -4)
        TaskAssignment.objects.get(task=r6.task, profile=p["executor2"]).mark_done()
        accept_execution(p["head"].user, r6.__class__.objects.get(pk=r6.pk))

        # 7. Returned for rework.
        d7 = incoming("Veb-sayt yangilanishi bo‘yicha takliflar", "Axborot xizmati (demo)", "AX-4/120")
        r7 = create_resolution(p["head"].user, d7, text="Takliflarni umumlashtiring.",
                               responsible_id=p["executor"].pk, due_date=today + timedelta(days=4))
        TaskAssignment.objects.get(task=r7.task, profile=p["executor"]).mark_done()
        return_for_rework(p["head"].user, r7.__class__.objects.get(pk=r7.pk), "Raqamli ko‘rsatkichlarni qo‘shing.")

        # 8. For information, acknowledged by one person.
        d8 = incoming("Bayram kunlari ish tartibi haqida", "Mehnat vazirligi (demo)", "MV-9/31")
        send_document(reg, d8, [p["lawyer"].pk, p["finance"].pk, p["executor"].pk], purpose="info")
        acknowledge(p["lawyer"].user, d8)

        # Outgoing: on approval, on signing, signed and delivered to the partner.
        def draft(author, summary, **extra):
            data = {"direction": "outgoing", "doc_type": str(letter.pk), "summary": summary, **extra}
            return create_draft(author.user, data, files=[pdf("chiquvchi.pdf", summary[:60])])

        o1 = draft(p["executor"], "Vazirlikka chorak hisobotini yuborish", correspondent_name="Raqamli texnologiyalar vazirligi (demo)")
        set_route(p["executor"].user, o1, [
            {"profile": p["lawyer"].pk, "order": 1},
            {"profile": p["finance"].pk, "order": 2}, {"profile": p["head"].pk, "order": 2, "is_strict": True},
            {"profile": p["director"].pk, "kind": "sign"},
        ])
        start_route(p["executor"].user, o1)
        decide(p["lawyer"].user, o1, "approved_with_remarks", "Sanani aniqlashtiring.")

        o2 = draft(p["lawyer"], "Hamkor bankka javob xati", correspondent_name="Hamkor bank (demo)")
        set_route(p["lawyer"].user, o2, [{"profile": p["head"].pk}, {"profile": p["signer"].pk, "kind": "sign"}])
        start_route(p["lawyer"].user, o2)
        decide(p["head"].user, o2, "approved")

        o3 = draft(p["executor"], "Hamkorlik memorandumi loyihasi", target_organization=str(partner.pk))
        set_route(p["executor"].user, o3, [{"profile": p["director"].pk, "kind": "sign"}])
        start_route(p["executor"].user, o3)
        sign(SimpleNamespace(user=p["director"].user, session={}), o3, {"password": password})

        draft(p["finance"], "Byudjet so‘rovnomasi (qoralama)", correspondent_name="Moliya vazirligi (demo)")

        # Internal order delivered after signing.
        i1 = create_draft(p["head"].user, {"direction": "internal", "doc_type": str(letter.pk),
                                           "summary": "Ichki nazorat tartibi to‘g‘risida buyruq"},
                          files=[pdf("buyruq.pdf", "Buyruq")])
        set_route(p["head"].user, i1, [{"profile": p["director"].pk, "kind": "sign"}],
                  [{"profile": p["executor"].pk, "purpose": "execution"}, {"profile": p["lawyer"].pk, "purpose": "info"}])
        start_route(p["head"].user, i1)
        sign(SimpleNamespace(user=p["director"].user, session={}), i1, {"password": password})

        # Citizen appeals with different deadlines.
        appeals = [
            ("Aliyev Vali", "31201199001234", "Mahalla ko‘chasini yoritish masalasi", "complaint", "portal", 1),
            ("Karimova Zuhra", "41503198705678", "Davlat xizmatlaridan foydalanishda muammo", "application", "written", 2),
            ("Rasulov Akmal", "", "Onlayn navbat tizimini yaxshilash taklifi", "proposal", "virtual", 3),
        ]
        for name, pin, summary, kind, channel, due_in in appeals:
            appeal = register_appeal(reg, {"applicant_full_name": name, "applicant_pin": pin, "phone": "+998901234567",
                                           "summary": summary, "appeal_type": kind, "channel": channel},
                                     files=[pdf("murojaat.pdf", summary[:60])])
            Document.objects.filter(pk=appeal.pk).update(control_due_date=today + timedelta(days=due_in))
            appeal.appeal.legal_due_date = today + timedelta(days=due_in)
            appeal.appeal.save(update_fields=["legal_due_date"])
            send_document(reg, appeal, [p["head"].pk], purpose="execution")

        # A chat.
        chat = get_or_create_direct(p["executor"], p["head"])
        send_message(p["head"], chat.pk, "Assalomu alaykum! Hisobot qachon tayyor bo‘ladi?")
        send_message(p["executor"], chat.pk, "Va alaykum assalom, ertaga tushlikkacha yuboraman.")
        send_message(p["head"], chat.pk, "Rahmat, kutaman.")

        # A delivered copy waits for the partner's registrar (box "Awaiting registration").
        assert Document.objects.filter(organization=partner, status="draft").exists()
        assert partner_reg
