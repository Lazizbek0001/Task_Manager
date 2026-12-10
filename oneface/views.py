
from authlib.integrations.base_client import OAuthError
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .auth import authenticate_username
from .client import oauth
from .links import link_user, sync_links
from .models import OneFaceLink

BACKEND = "django.contrib.auth.backends.ModelBackend"


def _start_oneface(request):
    return oauth.oneface.authorize_redirect(request, request.build_absolute_uri(reverse("oneface_callback")))


def oneface_login(request):
    """'Sign in with one-face'. ?account=<local user id> opens a specific linked account
    (that's what the 'Open as …' buttons on the one-face home page use)."""
    account = request.GET.get("account", "")
    if request.user.is_authenticated and (not account or account == str(request.user.pk)):
        return redirect("dashboard")
    request.session["oneface_account"] = account
    next_url = request.GET.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        request.session["oneface_next"] = next_url
    return _start_oneface(request)


def oneface_link(request):
    """Connect a Task Manager account to the person's one-face account.

    The person proves they own the account with its Task Manager password (one-face never
    sees it), then signs in to one-face, and we record the link.
    """
    if request.method == "POST":
        user = authenticate_username(request, request.POST.get("username", "").strip(), request.POST.get("password", ""))
        if user is None:
            messages.error(request, "Invalid username or password.")
            return redirect("oneface_link")
        request.session["oneface_link_user"] = user.pk
        return _start_oneface(request)
    return render(request, "oneface/link.html", {"oneface_url": settings.ONEFACE_URL})


def oneface_callback(request):
    try:
        token = oauth.oneface.authorize_access_token(request)  # checks state, PKCE, ID token signature
    except OAuthError as e:
        messages.error(request, f"Sign-in failed: {e.description or e.error}")
        return redirect("login")

    claims = token["userinfo"]
    sub = claims["sub"]
    oneface_name = claims.get("preferred_username", "")

    # 1) Finishing "connect an account"
    link_user_id = request.session.pop("oneface_link_user", None)
    if link_user_id:
        user = get_user_model().objects.get(pk=link_user_id)
        error = link_user(user, sub)
        if error:
            messages.error(request, f"Connected, but one-face could not be updated: {error}")
            return redirect("login")
        return redirect(f"{settings.ONEFACE_URL}/")  # back to the one-face home page, now listing this account

    # 2) Signing in. one-face says which accounts here belong to this person.
    if isinstance(claims.get("accounts"), list):
        sync_links(sub, claims["accounts"])
    links = OneFaceLink.objects.select_related("user").filter(sub=sub, user__is_active=True)
    account = request.session.pop("oneface_account", "")
    if account:
        links = links.filter(user_id=account if account.isdigit() else None)

    if not links:
        messages.error(
            request,
            f"The one-face account '{oneface_name}' is not connected to "
            f"{'this' if account else 'any'} Task Manager account. Connect it from your one-face home page.",
        )
        return redirect("login")

    if len(links) > 1:
        request.session["oneface_pending_sub"] = sub
        return redirect("oneface_choose")
    return _finish_login(request, links[0].user)


def oneface_choose(request):
    """One-face account linked to several Task Manager accounts: pick one."""
    sub = request.session.get("oneface_pending_sub")
    if not sub:
        return redirect("login")
    links = OneFaceLink.objects.select_related("user").filter(sub=sub, user__is_active=True).order_by("user__username")
    if request.method == "POST":
        link = links.filter(user_id=request.POST.get("user_id") or None).first()
        if link:
            del request.session["oneface_pending_sub"]
            return _finish_login(request, link.user)
    return render(request, "oneface/choose.html", {"links": links})


def _finish_login(request, user):
    next_url = request.session.get("oneface_next")
    login(request, user, backend=BACKEND)  # new session: copy what we still need
    messages.success(request, "You logged in successfully.")
    return redirect(next_url or "dashboard")


def oneface_logout(request):
    """Log out of Task Manager only. The one-face session is left alone: signing out of
    one-face itself is done on the one-face home page."""
    logout(request)
    messages.success(request, "You logged out successfully.")
    return redirect("login")


def oneface_manifest(request):
    """/.well-known/one-face.json: lets one-face register Task Manager by its address alone
    ("Register website" there reads this). URLs are absolute, for the address this request came in on."""
    return JsonResponse({
        "name": "Task Manager",
        "redirect_uris": [request.build_absolute_uri(reverse("oneface_callback"))],
        "post_logout_redirect_uris": [request.build_absolute_uri("/")],
        "link_url": request.build_absolute_uri(reverse("oneface_link")),
        "login_url": request.build_absolute_uri(reverse("oneface_login")),
        "manage_users": True,
    })
