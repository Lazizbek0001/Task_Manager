from .client import OneFaceError, report_account
from .models import OneFaceLink


def link_user(user, sub, provisioned=False):
    """Link a local user to a one-face account and show it on the one-face home page.

    Returns an error message if one-face could not be told (the local link is kept either way;
    `sync_oneface_users` re-sends it later).
    """
    OneFaceLink.objects.update_or_create(user=user, sub=sub, defaults={"provisioned": provisioned} if provisioned else {})
    try:
        report_account(sub, user)
    except OneFaceError as e:
        return str(e)
    return None


def sync_links(sub, account_ids):
    """Make the local links of one-face user <sub> match the accounts one-face lists for them
    (the `accounts` claim of the ID token). one-face is the source of truth: a superuser there
    can connect an account to a user or take it away, and it takes effect at the next sign-in.
    Links to accounts Task Manager created in one-face itself (provisioned) are never removed."""
    from django.contrib.auth import get_user_model

    wanted = {int(a) for a in account_ids if str(a).isdigit()}
    have = set(OneFaceLink.objects.filter(sub=sub).values_list("user_id", flat=True))
    for user in get_user_model().objects.filter(pk__in=wanted - have):
        OneFaceLink.objects.get_or_create(user=user, sub=sub)
    OneFaceLink.objects.filter(sub=sub, provisioned=False).exclude(user_id__in=wanted).delete()
