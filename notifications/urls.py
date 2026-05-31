from django.urls import path
from . import views

urlpatterns = [
    path("notifications/", views.notification_list, name="notification_list"),
path("api/notifications/", views.notification_list_json, name="notification_list_json"),
path("notifications/<int:pk>/read/", views.notification_mark_read, name="notification_mark_read"),

path("telegram/link/", views.telegram_link_page, name="telegram_link_page"),
path("telegram/link/code/", views.telegram_generate_code, name="telegram_generate_code"),
]
