from django.urls import path
from . import views

urlpatterns = [
    path('', views.groups_view),                                # GET, POST /api/groups/
    path('<int:room_id>/', views.group_detail),                 # GET /api/groups/<room_id>/
    path('<int:room_id>/members/me/', views.leave_group),       # DELETE /api/groups/<room_id>/members/me/
]