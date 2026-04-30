from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('users.urls')),
    path('api/friends/', include('friends.urls')),
    path('api/friends', include('friends.urls')),
    path('api/chat/', include('chat.urls')),
]