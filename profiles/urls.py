from django.urls import path
from . import views

urlpatterns = [
    path("list/", views.profile_list, name="profile_list"),
    path("add/", views.profile_add, name="profile_add"),

    path("data/", views.users_data, name="users_data"),
path("password/", views.user_password_change, name="user_password_change"),
path("tasks/", views.user_tasks, name="user_tasks"),
path("tasks/<int:task_id>/", views.user_task_detail, name="user_task_detail"),

path("tasks/<int:task_id>/accept/", views.user_task_accept, name="user_task_accept"),
path("tasks/<int:task_id>/start/", views.user_task_start, name="user_task_start"),
path("tasks/<int:task_id>/review/", views.user_task_review, name="user_task_review"),

path("tasks/<int:task_id>/comments/add/", views.user_task_add_comment, name="user_task_add_comment"),
path("tasks/<int:task_id>/attachments/add/", views.user_task_add_attachment, name="user_task_add_attachment"),


    path("<int:pk>/edit/", views.profile_edit, name="profile_edit"),
    path("<int:pk>/delete/", views.profile_delete, name="profile_delete"),
    path("<int:pk>/reset-password/", views.profile_reset_password, name="profile_reset_password"),
]
