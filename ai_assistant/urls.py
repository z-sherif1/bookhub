from django.urls import path
from . import views

urlpatterns = [
    path("chat/", views.chat_page, name="chat_page"),
    path("send-message/", views.chat_view, name="send_message"),
]