from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    # users.urls 内已包含了 auth/ 和 users/ 的路径
    path('api/', include('users.urls')),
    path('api/friends/', include('friends.urls')),
    path('api/', include('chat.urls')),
]
