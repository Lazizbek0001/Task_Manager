from django.db import migrations

DOCUMENT_TYPES = [
    ("letter", "Letter", 10),
    ("order", "Order", 20),
    ("service-letter", "Service letter", 30),
    ("directive", "Directive", 40),
    ("instruction-letter", "Instruction letter", 50),
    ("protocol", "Protocol", 60),
    ("appeal", "Citizen appeal", 70),
    ("legislation", "Legislative act", 80),
]

HASHTAGS = [
    ("Urgent", "#f43f5e"),
    ("Reply letter", "#38bdf8"),
    ("For the record", "#a1a1aa"),
]


def seed(apps, schema_editor):
    DocumentType = apps.get_model("documents", "DocumentType")
    Hashtag = apps.get_model("documents", "Hashtag")
    for code, name, order in DOCUMENT_TYPES:
        DocumentType.objects.get_or_create(organization=None, code=code, defaults={"name": name, "order": order})
    for name, color in HASHTAGS:
        Hashtag.objects.get_or_create(organization=None, name=name, defaults={"color": color})


def unseed(apps, schema_editor):
    apps.get_model("documents", "DocumentType").objects.filter(
        organization=None, code__in=[c for c, _, _ in DOCUMENT_TYPES], documents__isnull=True,
    ).delete()
    apps.get_model("documents", "Hashtag").objects.filter(organization=None, name__in=[n for n, _ in HASHTAGS]).delete()


class Migration(migrations.Migration):
    dependencies = [("documents", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
