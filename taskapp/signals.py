"""Signals other apps can listen to without taskapp importing them.

Both are sent after the surrounding transaction commits, with
`sender=Task, task=<Task>, actor=<Profile or None>`.
"""
from django.dispatch import Signal

task_completed = Signal()
task_review_rejected = Signal()
