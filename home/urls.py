from django.urls import path, include

from . import views
urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("login/", views.login_page, name="login_page"),
    path("logout/", views.logout_page, name="logout"),
]