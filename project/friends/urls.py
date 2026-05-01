from django.urls import path
from . import views

urlpatterns = [

    path('', views.get_friend_list),

    path('requests/sent', views.get_sent_requests),
    path('requests', views.get_received_requests),        # GET
    path('requests/send', views.send_friend_request),     # POST

    path('requests/<int:request_id>/accept', views.accept_friend_request),
    path('requests/<int:request_id>/reject', views.reject_friend_request),

    path('<int:user_id>', views.delete_friend),
]