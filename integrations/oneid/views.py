from django.contrib.auth import authenticate, login
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from integrations.oneid.backend import stub_enabled


def oneid_start(request):
    """Development stub of the OneID login: enter a PINFL instead of going to id.egov.uz."""
    if not stub_enabled():
        raise Http404
    error = ""
    if request.method == "POST":
        user = authenticate(request, oneid_pin=request.POST.get("pin", ""))
        if user is not None:
            login(request, user, backend="integrations.oneid.backend.OneIDBackend")
            return redirect("home")
        error = _("No active employee with this PINFL.")
    return render(request, "integrations/oneid_stub.html", {"error": error})
