from django.urls import path, include

from . import views

from organizations.views import branch_list, branch_create, branch_edit, branch_delete, organization_create, organization_delete, organization_edit, organization_list

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("login/", views.login_page, name="login_page"),
    path("logout/", views.logout_page, name="logout"),

    path("branches/", branch_list, name="branch_list"),
    path("branches/add/", branch_create, name="branch_create"),
    path("branches/<int:pk>/edit/", branch_edit, name="branch_edit"),
    path("branches/<int:pk>/delete/", branch_delete, name="branch_delete"),


    path("organizations/", organization_list, name="organization_list"),
    path("organizations/add/", organization_create, name="organization_create"),
    path("organizations/<int:pk>/edit/", organization_edit, name="organization_edit"),
    path("organizations/<int:pk>/delete/", organization_delete, name="organization_delete"),


]