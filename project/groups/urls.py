from django.urls import path

from . import views

urlpatterns = [
    path('', views.groups_view),
    path('<int:room_id>', views.group_detail),
    path('<int:room_id>/', views.group_detail),
    path('<int:room_id>/members/me', views.leave_group),
    path('<int:room_id>/members/me/', views.leave_group),
]
