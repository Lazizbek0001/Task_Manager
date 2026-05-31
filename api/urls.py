from django.urls import path
from . import views

urlpatterns = [
    path("branches/", views.branches_json, name="branches_json"),
    path("profiles/", views.profile_list_json, name="profile_list_json"),
    path("tasks/", views.task_list_json, name="task_list_json"),
    path("prizes/", views.prize_list_json, name="prize_list_json"),
    path("prizes/history/", views.prize_history_json, name="prize_history_json"),
    path("prizes/redemptions/", views.prize_redemption_list_json, name="prize_redemption_list_json"),



]



