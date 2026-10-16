from django.urls import path

from integrations.oneid import views

urlpatterns = [
    path("oneid/", views.oneid_start, name="oneid_start"),
]
