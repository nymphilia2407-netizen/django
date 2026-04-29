from django.db import models
from django.conf import settings

class Conversation(models.Model):
    """会话表，可以是私聊或群聊"""
    TYPE_CHOICES = (('private', 'Private'), ('group', 'Group'))
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='private')
    name = models.CharField(max_length=100, blank=True) # 群聊名称
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class ConversationParticipant(models.Model):
    """会话参与者"""
    ROLE_CHOICES = (('owner', 'Owner'), ('admin', 'Admin'), ('member', 'Member'))
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='member') # 群聊角色
    is_muted = models.BooleanField(default=False) # 消息免打扰
    is_pinned = models.BooleanField(default=False) # 置顶
    last_read_message_id = models.BigIntegerField(null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

class Message(models.Model):
    """消息表"""
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    reply_to = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='replies') # 回复功能关联

class GroupAnnouncement(models.Model):
    """群公告表"""
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
