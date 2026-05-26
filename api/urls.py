from django.urls import path
from . import views

urlpatterns = [
    path("branches/", views.branches_json, name="branches_json"),
    path("profiles/", views.profile_list_json, name="profile_list_json"),
]



