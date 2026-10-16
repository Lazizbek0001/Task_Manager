from django.urls import path

from chat import views

urlpatterns = [
    path("", views.chat_page, name="chat"),
    path("files/<int:message_id>/", views.chat_file, name="chat_file"),
    path("api/conversations/", views.conversation_list, name="chat_api_conversations"),
    path("api/conversations/direct/", views.conversation_direct, name="chat_api_direct"),
    path("api/conversations/<int:pk>/messages/", views.messages, name="chat_api_messages"),
    path("api/people/", views.people, name="chat_api_people"),
    path("api/unread/", views.unread, name="chat_api_unread"),
]
