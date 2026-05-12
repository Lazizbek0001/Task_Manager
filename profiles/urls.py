from django.urls import path, include
from . import views

urlpatterns = [
    path('login/', views.login_page, name='login_page'),
    path('login/api/', views.login_api, name='login_api'),
    path('logout/', views.logout_view, name='logout'),
]
