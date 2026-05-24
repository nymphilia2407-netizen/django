from django.urls import path
from . import views

urlpatterns_conversations = [
    path('mentions/unread/', views.get_unread_mentions),          # GET /api/conversations/mentions/unread/
    path('mentions/<int:mention_id>/read/', views.mark_mention_read),  # POST /api/conversations/mentions/<id>/read/
    path('messages/search/', views.search_messages),             # GET /api/conversations/messages/search/?q=keyword
    path('', views.conversation_list),                           # GET /api/conversations/
    path('<int:conv_id>/settings/', views.conversation_settings), # PUT /api/conversations/<id>/settings/
    path('<int:conv_id>/messages/<int:message_id>/', views.delete_message),  # DELETE 单条消息（新增）
    path('<int:conv_id>/messages/', views.conversation_messages), # GET|DELETE 清空聊天记录
]

urlpatterns_user = [
    path('invitations/', views.my_invitations),                   # GET /api/user/invitations/
    path('invitations/<int:invitation_id>/', views.respond_to_invitation),  # PUT|PATCH /api/user/invitations/<id>/
]

urlpatterns_groups = [
    path('', views.group_manage),                                # GET, POST /api/groups/
    path('<int:group_id>/avatar/', views.group_avatar),          # PUT /api/groups/<id>/avatar/
    path('<int:group_id>/', views.group_detail),                 # GET /api/groups/<id>/
    path('<int:group_id>/invitations/', views.group_invitations),
    path('<int:group_id>/members/', views.group_members),        # POST|DELETE|PUT /api/groups/<id>/members/
    path('<int:group_id>/members/me/', views.group_quit),        # DELETE /api/groups/<id>/members/me/
    path('<int:group_id>/members/<int:user_id>/mute/', views.group_mute_member), # PATCH, PUT /api/groups/<id>/members/<uid>/mute/
    path('<int:group_id>/announcements/pending/', views.group_pending_announcement), # GET
    path('<int:group_id>/announcements/', views.group_announcements), # POST /api/groups/<id>/announcements/
    path('<int:group_id>/announcements/<int:announcement_id>/ack/', views.acknowledge_announcement), # POST
    path('<int:group_id>/announcements/<int:announcement_id>/', views.group_announcement_detail), # PUT|DELETE
    path('<int:group_id>/invitations/<int:invitation_id>/', views.process_invitation),
]