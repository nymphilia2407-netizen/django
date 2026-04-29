from django.urls import path
from . import views

urlpatterns = [
    path('', views.get_friend_list),
    path('requests', views.friend_requests_dispatch),        # 合并 GET / POST 到同一个路由

    path('requests/<int:request_id>/accept', views.accept_friend_request),
    path('requests/<int:request_id>/reject', views.reject_friend_request),

    path('<int:friend_id>/group', views.change_friend_group),
    path('<int:user_id>', views.delete_friend),
]
