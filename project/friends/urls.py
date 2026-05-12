from django.urls import path
from . import views

urlpatterns = [
    path('', views.get_friend_list, name='friend-list'),                            # GET /api/friends/
    path('groups/', views.get_friend_groups, name='friend-groups'),
    path('requests/sent/', views.get_sent_requests, name='friend-requests-sent'),   # GET /api/friends/requests/sent/
    path('requests/', views.friend_requests_dispatch, name='friend-requests'),      # GET, POST /api/friends/requests/
    path('requests/<int:request_id>/accept/', views.accept_friend_request, name='accept-friend-request'), # POST /api/friends/requests/<request_id>/accept/
    path('requests/<int:request_id>/reject/', views.reject_friend_request, name='reject-friend-request'), # POST /api/friends/requests/<request_id>/reject/
    path('<int:friend_id>/group/', views.change_friend_group, name='change-friend-group'),                # PUT /api/friends/<friend_id>/group/
    path('<int:friend_id>/', views.delete_friend, name='delete-friend'),                                 # DELETE /api/friends/<friend_id>/
    path('<int:friend_id>/info/', views.info_friend, name='info-friend'),                                 # DELETE /api/friends/<friend_id>/
]