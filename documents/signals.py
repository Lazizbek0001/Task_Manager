"""Keep documents in sync with task changes made anywhere (including the old /task/ pages)."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from taskapp.models import Task
from taskapp.signals import task_completed, task_review_rejected


def _resolution(task):
    from documents.models import Resolution

    return Resolution.objects.select_related("document").filter(task=task).first()


@receiver(post_save, sender=Task, dispatch_uid="documents_task_saved")
def task_saved(sender, instance, **kwargs):
    from documents.services.control import recompute_document

    resolution = _resolution(instance)
    if resolution:
        recompute_document(resolution.document)


@receiver(task_completed, dispatch_uid="documents_task_completed")
def task_was_completed(sender, task, **kwargs):
    from documents.services.control import recompute_document

    resolution = _resolution(task)
    if resolution:
        recompute_document(resolution.document)


@receiver(task_review_rejected, dispatch_uid="documents_task_rejected")
def task_was_rejected(sender, task, **kwargs):
    from documents.services.control import recompute_document
    from documents.services.resolutions import mark_rework

    resolution = _resolution(task)
    if resolution:
        if resolution.status != "rework":
            mark_rework(resolution)
        recompute_document(resolution.document)
