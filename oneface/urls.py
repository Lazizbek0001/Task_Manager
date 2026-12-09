from django.urls import path

from . import views

urlpatterns = [
    path("callback/", views.oneface_callback, name="oneface_callback"),
    path("link/", views.oneface_link, name="oneface_link"),
    path("choose/", views.oneface_choose, name="oneface_choose"),
]
