from django.contrib import admin
from django.urls import path, include

from users.urls import urlpatterns_auth, urlpatterns_users
from chat.urls import urlpatterns_conversations, urlpatterns_groups

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include(urlpatterns_auth)),          # 直接使用导入的列表
    path('api/users/', include(urlpatterns_users)),
    path('api/friends/', include('friends.urls')),
    path('api/friends', include('friends.urls')),
    # 删除重复的 path('api/friends', ...)
    path('api/conversations/', include(urlpatterns_conversations)),
    path('api/groups/', include(urlpatterns_groups)),
]