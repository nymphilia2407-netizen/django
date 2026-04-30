from django.urls import path
from . import views

urlpatterns = [
    # 会话与历史消息模块
    path('conversations', views.conversation_list),
    path('conversations/<int:conv_id>/settings', views.conversation_settings),
    path('conversations/<int:conv_id>/messages', views.conversation_messages),

    # 群聊管理模块
    path('groups', views.group_manage),
    path('groups/<int:group_id>', views.group_detail),
    path('groups/<int:group_id>/members', views.group_members),
    path('groups/<int:group_id>/members/me', views.group_quit),
    path('groups/<int:group_id>/announcements', views.group_announcements),
    path('groups/<int:group_id>/invitations/<int:invitation_id>', views.process_invitation, name='process-invitation'),
]