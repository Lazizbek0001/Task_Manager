"""Resolutions: a head's instruction that turns a document into executable work.

Each resolution creates one taskapp.Task (leader = responsible executor,
assignments for the responsible and co-executors). Executors work through
the existing "My tasks" pages; controllers accept or return the work here.
"""
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from documents.models import DocumentEvent, DocumentRecipient, Resolution
from documents.notify import notify
from documents.permissions import capability, get_profile, is_branch_admin, is_org_admin
from documents.services.control import recompute_document
from documents.services.errors import ServiceError
from profiles.models import Profile
from taskapp.models import Task, TaskAssignment
from taskapp.services.review import TaskReviewError, complete_task, reject_task_review


def _date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ServiceError(_("Invalid date."))


def can_write_resolution(user, document, parent=None):
    profile = get_profile(user)
    if not profile or document.status in ("draft", "cancelled") or profile.organization_id != document.organization_id:
        return False
    if parent is not None:  # delegation down the chain
        return parent.responsible_id == profile.id and parent.status in ("active", "rework")
    return is_org_admin(profile) or is_branch_admin(profile) or capability(profile).is_head


def can_control(user, resolution):
    profile = get_profile(user)
    if not profile or profile.organization_id != resolution.document.organization_id:
        return False
    return (
        profile.id in (resolution.controller_id, resolution.author_id)
        or is_org_admin(profile)
        or capability(profile).is_controller
    )


def _profiles(document, ids):
    ids = {int(pk) for pk in ids if str(pk).isdigit()}
    found = list(Profile.objects.filter(pk__in=ids, organization_id=document.organization_id))
    if len(found) != len(ids):
        raise ServiceError(_("Some employees are not in this organization."))
    return found


def create_resolution(user, document, text, responsible_id, co_executor_ids=(), due_date=None,
                      controller_id=None, info_ids=(), parent=None):
    if not can_write_resolution(user, document, parent):
        raise ServiceError(_("You cannot write a resolution on this document."), status=403)
    text = (text or "").strip()
    if not text:
        raise ServiceError(_("Resolution text is required."))
    (responsible,) = _profiles(document, [responsible_id]) if str(responsible_id or "").isdigit() else (None,)
    if responsible is None:
        raise ServiceError(_("Choose the responsible executor."))
    co_executors = [p for p in _profiles(document, co_executor_ids) if p.pk != responsible.pk]
    info = _profiles(document, info_ids)
    controller = _profiles(document, [controller_id])[0] if str(controller_id or "").isdigit() else None
    due = _date(due_date) if isinstance(due_date, str) else due_date
    if due is None and document.direction == "appeal" and hasattr(document, "appeal"):
        due = document.appeal.legal_due_date
    if due and due < timezone.localdate():
        raise ServiceError(_("Deadline cannot be in the past."))

    author = get_profile(user)
    executors = [responsible] + co_executors
    branches = {p.branch_id for p in executors}
    with transaction.atomic():
        task = Task.objects.create(
            organization=document.organization,
            branch_id=branches.pop() if len(branches) == 1 else None,
            title=f"{document.reg_code}: {document.summary}"[:255],
            description=text,
            created_by=author,
            task_leader=responsible,
            start_date=timezone.localdate(),
            due_date=due,
        )
        TaskAssignment.objects.bulk_create(
            [TaskAssignment(task=task, profile=p, assigned_by=author) for p in executors]
        )
        resolution = Resolution.objects.create(
            document=document, parent=parent, author=author, author_user=user, text=text, due_date=due,
            responsible=responsible, controller=controller or author, task=task,
        )
        resolution.co_executors.set(co_executors)

        rows = [(responsible, "execution")] + [(p, "co_execution") for p in co_executors] + [(p, "info") for p in info]
        for profile, purpose in rows:
            DocumentRecipient.objects.update_or_create(
                document=document, profile=profile, purpose=purpose,
                defaults={"sent_by": author, "resolution": resolution},
            )
            notify(profile, _("Resolution on document %(code)s") % {"code": document.reg_code}, text[:200], document)

        DocumentEvent.objects.create(
            document=document, kind="resolution", actor=author, actor_user=user,
            payload={"resolution": resolution.pk, "responsible": responsible.full_name,
                     "due_date": due.isoformat() if due else None},
        )
        recompute_document(document)
    return resolution


def _checked(user, resolution, allowed):
    if not can_control(user, resolution):
        raise ServiceError(_("You do not control this resolution."), status=403)
    if resolution.status not in allowed:
        raise ServiceError(_("This action is not available in the current status."))


def accept_execution(user, resolution):
    _checked(user, resolution, ("on_review",))
    with transaction.atomic():
        try:
            complete_task(resolution.task, actor=get_profile(user))
        except TaskReviewError as error:
            raise ServiceError(error.message, error.status)
        DocumentEvent.objects.create(document=resolution.document, kind="accepted", actor=get_profile(user), actor_user=user,
                                     payload={"resolution": resolution.pk})
        recompute_document(resolution.document)
    return resolution


def return_for_rework(user, resolution, comment):
    _checked(user, resolution, ("on_review",))
    with transaction.atomic():
        try:
            reject_task_review(resolution.task, actor=get_profile(user), comment=comment)
        except TaskReviewError as error:
            raise ServiceError(error.message, error.status)
        mark_rework(resolution)
        DocumentEvent.objects.create(document=resolution.document, kind="rework", actor=get_profile(user), actor_user=user,
                                     payload={"resolution": resolution.pk, "comment": comment[:500]})
        recompute_document(resolution.document)
    return resolution


def mark_rework(resolution):
    """Called for every rejected review, including rejections made on the old task pages."""
    Resolution.objects.filter(pk=resolution.pk).update(status="rework", rework_count=resolution.rework_count + 1)
    resolution.status = "rework"
    resolution.rework_count += 1


def retake_under_control(user, resolution, due_date, comment=""):
    """Reopen completed work with a new deadline."""
    _checked(user, resolution, ("completed",))
    due = _date(due_date) if isinstance(due_date, str) else due_date
    if not due or due < timezone.localdate():
        raise ServiceError(_("Choose a new deadline in the future."))
    task = resolution.task
    with transaction.atomic():
        Task.objects.filter(pk=task.pk).update(
            status="in_progress", completed_at=None, completed_by=None, extended_date=due, updated=timezone.now(),
        )
        TaskAssignment.objects.filter(task=task, status="done").update(status="in_progress")
        Resolution.objects.filter(pk=resolution.pk).update(
            status="active", is_controlled=True, retaken_count=resolution.retaken_count + 1, completed_at=None,
        )
        DocumentEvent.objects.create(document=resolution.document, kind="retaken", actor=get_profile(user), actor_user=user,
                                     payload={"resolution": resolution.pk, "due_date": due.isoformat(), "comment": comment[:500]})
        for profile in [resolution.responsible, *resolution.co_executors.all()]:
            notify(profile, _("Document %(code)s re-taken under control") % {"code": resolution.document.reg_code},
                   comment[:200], resolution.document)
        resolution.refresh_from_db()
        recompute_document(resolution.document)
    return resolution


def remove_from_control(user, resolution):
    _checked(user, resolution, ("active", "rework", "on_review", "completed"))
    with transaction.atomic():
        Resolution.objects.filter(pk=resolution.pk).update(is_controlled=False)
        resolution.is_controlled = False
        DocumentEvent.objects.create(document=resolution.document, kind="uncontrolled", actor=get_profile(user),
                                     actor_user=user, payload={"resolution": resolution.pk})
        recompute_document(resolution.document)
    return resolution


def cancel_resolution(user, resolution):
    _checked(user, resolution, ("active", "rework", "on_review"))
    with transaction.atomic():
        resolution.task.cancel(get_profile(user))
        recompute_document(resolution.document)
    return resolution
