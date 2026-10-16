from django.urls import path

from taskapp import stats_views

urlpatterns = [
    path("employees/", stats_views.employee_stats, name="employee_stats"),
    path("employees/data/", stats_views.employee_stats_json, name="employee_stats_json"),
    path("employees/export/", stats_views.employee_stats_export, name="employee_stats_export"),
]
