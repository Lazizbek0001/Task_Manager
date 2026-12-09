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
