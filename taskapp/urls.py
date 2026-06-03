from django.urls import path
from . import views

urlpatterns = [
    path("list/", views.task_list, name="task_list"),
    path("create/", views.task_create, name="task_create"),
    path("<int:pk>/assign/", views.task_assign, name="task_assign"),
    path("<int:pk>/cancel/", views.task_cancel, name="task_cancel"),
    path("<int:pk>/complete/", views.task_complete, name="task_complete"),
    path("<int:pk>/reject-review/", views.task_reject_review, name="task_reject_review"),
    path('<int:pk>/delete/', views.task_delete, name='task_delete'),
    

    path("<int:pk>/edit/", views.task_edit, name="task_edit"),

    path("reviews/", views.task_review_list, name="task_review_list"),

    
    ]
