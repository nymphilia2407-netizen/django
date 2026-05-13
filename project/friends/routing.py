from django.urls import path
from . import consumers

websocket_urlpatterns = [
    path('ws/friend-requests/', consumers.FriendRequestConsumer.as_asgi()),
]