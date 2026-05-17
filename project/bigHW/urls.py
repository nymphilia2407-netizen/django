from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


def health_check(request):
    return HttpResponse("OK")

from users.urls import urlpatterns_auth, urlpatterns_users
from chat.urls import urlpatterns_conversations, urlpatterns_groups, urlpatterns_user

urlpatterns = [
    path('', health_check),
    path('health/', health_check),
    path('admin/', admin.site.urls),
    path('api/auth/', include(urlpatterns_auth)),
    path('api/users/', include(urlpatterns_users)),
    path('api/friends/', include('friends.urls')),
    path('api/conversations/', include(urlpatterns_conversations)),
    path('api/groups/', include(urlpatterns_groups)),
    path('api/user/', include(urlpatterns_user)),
]
