from django.urls import path
from . import views

urlpatterns = [
    path("list/", views.profile_list, name="profile_list"),
    path("add/", views.profile_add, name="profile_add"),

]
