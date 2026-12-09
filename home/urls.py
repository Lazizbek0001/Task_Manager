from django.urls import path, include

from . import views
from oneface import views as oneface_views

from organizations.views import branch_list, branch_create, branch_edit, branch_delete, organization_create, organization_delete, organization_edit, organization_list

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("login/", views.login_page, name="login"),
    path("login/one-face/", oneface_views.oneface_login, name="oneface_login"),
    path("logout/", oneface_views.oneface_logout, name="logout"),

    path("branches/", branch_list, name="branch_list"),
    path("branches/add/", branch_create, name="branch_create"),
    path("branches/<int:pk>/edit/", branch_edit, name="branch_edit"),
    path("branches/<int:pk>/delete/", branch_delete, name="branch_delete"),


    path("organizations/", organization_list, name="organization_list"),
    path("organizations/add/", organization_create, name="organization_create"),
    path("organizations/<int:pk>/edit/", organization_edit, name="organization_edit"),
    path("organizations/<int:pk>/delete/", organization_delete, name="organization_delete"),
    path("prizes/", views.prize_list, name="prize_list"),
    path("prizes/add/", views.prize_create, name="prize_create"),
    path("prizes/<int:pk>/edit/", views.prize_edit, name="prize_edit"),
    path("prizes/<int:pk>/delete/", views.prize_delete, name="prize_delete"),
    path("prizes/<int:pk>/redeem/", views.prize_redeem, name="prize_redeem"),
    path("prizes/history/", views.prize_history, name="prize_history"),
    
    path("prizes/redemptions/", views.prize_redemption_list, name="prize_redemption_list"),

    path(
        "prizes/redemptions/<int:pk>/approve/",
        views.prize_redemption_approve,
        name="prize_redemption_approve",
    ),

    path(
        "prizes/redemptions/<int:pk>/reject/",
        views.prize_redemption_reject,
        name="prize_redemption_reject",
    ),
]