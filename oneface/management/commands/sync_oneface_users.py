from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from oneface.client import OneFaceError, create_user, report_account
from oneface.links import link_user
from oneface.models import OneFaceLink


class Command(BaseCommand):
    help = (
        "Copy every local user without a one-face link into one-face (keeping their current "
        "password) and link them, then make sure one-face lists every link. Safe to run more than once."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only show what would happen.")

    def handle(self, dry_run, **opts):
        users = get_user_model().objects.filter(oneface_links__isnull=True).order_by("id")
        done, skipped = 0, []
        for user in users:
            if dry_run:
                self.stdout.write(f"would copy: {user.username}")
                continue
            if not user.has_usable_password():
                skipped.append((user.username, "no usable password"))
                continue
            try:
                sub = create_user(
                    username=user.username,
                    password_hash=user.password,  # same hash format, so the password stays the same
                    first_name=user.first_name,
                    last_name=user.last_name,
                    email=user.email,
                )
            except OneFaceError as e:
                skipped.append((user.username, str(e)))
                continue
            link_user(user, sub, provisioned=True)
            done += 1
            self.stdout.write(self.style.SUCCESS(f"linked: {user.username} -> one-face #{sub}"))

        if not dry_run:
            self.stdout.write(f"\n{done} linked, {len(skipped)} skipped.")
            for link in OneFaceLink.objects.select_related("user"):
                try:
                    report_account(link.sub, link.user)
                except OneFaceError as e:
                    skipped.append((link.user.username, f"could not update one-face: {e}"))
        for username, reason in skipped:
            self.stdout.write(self.style.WARNING(f"skipped {username}: {reason}"))
