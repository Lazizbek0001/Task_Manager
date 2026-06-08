from django.urls import path

from api.task_view import task_ai_review_check, task_review_list_json
from . import views

urlpatterns = [
    path("branches/", views.branches_json, name="branches_json"),
    path("profiles/", views.profile_list_json, name="profile_list_json"),
    path("tasks/", views.task_list_json, name="task_list_json"),
    path("prizes/", views.prize_list_json, name="prize_list_json"),
    path("prizes/history/", views.prize_history_json, name="prize_history_json"),
    path("prizes/redemptions/", views.prize_redemption_list_json, name="prize_redemption_list_json"),

    path("dashboard/summary/", views.dashboard_summary_json, name="dashboard_summary_json"),
    path("dashboard/top-wallets/", views.dashboard_top_wallets_json, name="dashboard_top_wallets_json"),
    path("dashboard/top-task-people/", views.dashboard_top_task_people_json, name="dashboard_top_task_people_json"),
    path("dashboard/calendar/", views.dashboard_calendar_json, name="dashboard_calendar_json"),
    path("dashboard/calendar/tasks/", views.dashboard_calendar_tasks_json, name="dashboard_calendar_tasks_json"),
    path("dashboard/latest-tasks/", views.dashboard_latest_tasks_json, name="dashboard_latest_tasks_json"),

    path("users/tasks/assignments/", views.user_task_assignments_json, name="user_task_assignments_json"),
    path("users/tasks/leading/", views.user_leading_tasks_json, name="user_leading_tasks_json"),

    path("reviews/json/", task_review_list_json, name="task_review_list_json"),
    path("<int:pk>/ai-review/", task_ai_review_check, name="task_ai_review_check"),
]



