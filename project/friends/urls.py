from django.urls import path
from . import views

urlpatterns = [
    # GET /api/friends
    path('', views.get_friend_list, name='friend-list'),
    # GET /api/friends/requests/sent（需写在 requests 与 requests/<id>/… 之前）
    path('requests/sent', views.get_sent_requests, name='friend-requests-sent'),
    # GET, POST /api/friends/requests
    path('requests', views.friend_requests_dispatch, name='friend-requests'),
    # POST /api/friends/requests/<request_id>/accept
    path('requests/<int:request_id>/accept', views.accept_friend_request, name='accept-friend-request'),
    # POST /api/friends/requests/<request_id>/reject
    path('requests/<int:request_id>/reject', views.reject_friend_request, name='reject-friend-request'),
    # PUT /api/friends/<friend_id>/group
    path('<int:friend_id>/group', views.change_friend_group, name='change-friend-group'),
    # DELETE /api/friends/<friend_id>
    path('<int:friend_id>', views.delete_friend, name='delete-friend'),
]