from django.urls import path
from . import views

urlpatterns = [
    path('rooms/', views.get_chat_rooms),
    path('send/', views.send_message),
    path('messages/<int:room_id>/', views.get_messages),
]