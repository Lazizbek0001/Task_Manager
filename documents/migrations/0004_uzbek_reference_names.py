from django.db import migrations

TYPE_NAMES = {
    "letter": ("Letter", "Xat"),
    "order": ("Order", "Buyruq"),
    "service-letter": ("Service letter", "Xizmat xati"),
    "directive": ("Directive", "Farmoyish"),
    "instruction-letter": ("Instruction letter", "Ko‘rsatma xati"),
    "protocol": ("Protocol", "Bayonnoma"),
    "appeal": ("Citizen appeal", "Fuqaro murojaati"),
    "legislation": ("Legislative act", "Qonunchilik hujjati"),
}
HASHTAG_NAMES = {"Urgent": "Shoshilinch", "Reply letter": "Javob xati", "For the record": "Ma’lumot uchun"}


def rename(apps, schema_editor, forward=True):
    DocumentType = apps.get_model("documents", "DocumentType")
    Hashtag = apps.get_model("documents", "Hashtag")
    for code, (en, uz) in TYPE_NAMES.items():
        old, new = (en, uz) if forward else (uz, en)
        DocumentType.objects.filter(organization=None, code=code, name=old).update(name=new)
    for en, uz in HASHTAG_NAMES.items():
        old, new = (en, uz) if forward else (uz, en)
        Hashtag.objects.filter(organization=None, name=old).update(name=new)


class Migration(migrations.Migration):
    dependencies = [("documents", "0003_resolutions")]
    operations = [migrations.RunPython(rename, lambda a, s: rename(a, s, forward=False))]
