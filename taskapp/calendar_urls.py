from django.urls import path

from . import calendar_views

urlpatterns = [
    path("", calendar_views.task_calendar, name="task_calendar"),
    path("data/", calendar_views.task_calendar_json, name="task_calendar_json"),
]
