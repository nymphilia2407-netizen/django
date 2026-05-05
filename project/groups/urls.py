from django.urls import path
from . import views

urlpatterns = [
    # 群列表 & 创建群
    path('', views.groups_view),  
    # GET  /api/groups/
    # POST /api/groups/

    # 群详情
    path('<int:group_id>/', views.group_detail),  
    # GET /api/groups/<group_id>/

    # 退群（当前用户）
    path('<int:group_id>/members/me/', views.leave_group),  
    # DELETE /api/groups/<group_id>/members/me/
]