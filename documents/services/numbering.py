"""Registration numbers: one journal per organization, direction and year."""
from django.db import IntegrityError, transaction
from django.db.models import F

from documents.models import RegistrationJournal

DEFAULT_PREFIXES = {"incoming": "", "outgoing": "", "internal": "I-", "appeal": "M-"}


def format_code(journal, number):
    return f"{journal.prefix}{number:02d}/{journal.year % 100:02d}"


def allocate_number(organization, direction, on_date):
    """Reserve the next number. Returns (journal, number, code). Must run inside a transaction."""
    for attempt in range(2):
        try:
            with transaction.atomic():
                journal, _ = RegistrationJournal.objects.get_or_create(
                    organization=organization,
                    direction=direction,
                    year=on_date.year,
                    defaults={"prefix": DEFAULT_PREFIXES.get(direction, "")},
                )
                RegistrationJournal.objects.filter(pk=journal.pk).update(next_number=F("next_number") + 1)
                journal.refresh_from_db()
                number = journal.next_number - 1
                return journal, number, format_code(journal, number)
        except IntegrityError:
            if attempt:
                raise
    raise RuntimeError("unreachable")
