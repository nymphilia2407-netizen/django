from django.db import models
from django.conf import settings
from django.db.models import JSONField
from django.utils import timezone

class Conversation(models.Model):
    """会话模型 (私聊或群聊)"""
    is_group=models.BooleanField(default=False)
    name=models.CharField(max_length=128,blank=True,null=True) # 群聊名称
    avatar=models.TextField(blank=True,default="")             # 会话头像（群聊可自定义）
    created_at=models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name if self.name else f"Conversation {self.id}"

class ConversationParticipant(models.Model):
    """会话参与者与设置"""
    ROLE_CHOICES=(('owner','Owner'),('admin','Admin'),('member','Member'))
    
    conversation=models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='participants')
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    role=models.CharField(max_length=10,choices=ROLE_CHOICES,default='member')
    is_muted=models.BooleanField(default=False)
    is_pinned=models.BooleanField(default=False)
    last_read_message_id=models.BigIntegerField(null=True,blank=True)
    muted_until=models.DateTimeField(null=True,blank=True,verbose_name='禁言截止时间')
    deleted_at = models.DateTimeField(null=True, blank=True, verbose_name='清空聊天记录时间')
    joined_at = models.DateTimeField(default=timezone.now, verbose_name='加入时间')
    last_acknowledged_announcement_id = models.BigIntegerField(null=True, blank=True, verbose_name='已确认的最新群公告 ID')
    announcement_acknowledged_at = models.DateTimeField(null=True, blank=True, verbose_name='群公告确认时间')

    class Meta:
        unique_together=('conversation','user')
        indexes=[
            models.Index(fields=['user','conversation']),
            models.Index(fields=['conversation','user']),
        ]

class Message(models.Model):
    """聊天记录"""
    conversation=models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='messages')
    sender=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True)
    content=models.TextField()
    content_search=models.TextField(blank=True,default="",verbose_name='明文搜索索引（不加密）')
    timestamp=models.DateTimeField(auto_now_add=True)
    reply_to=models.ForeignKey('self',on_delete=models.SET_NULL,null=True,blank=True,related_name='replies')
    is_deleted=models.BooleanField(default=False) # 逻辑删除
    reply_count=models.PositiveIntegerField(default=0)
    mentioned_users = JSONField(default=list, blank=True, verbose_name='被@的用户ID列表')

    class Meta:
        indexes=[
            models.Index(fields=['conversation','-timestamp']),
            models.Index(fields=['conversation','is_deleted','-timestamp']),
        ]

class GroupAnnouncement(models.Model):
    """群公告"""
    conversation=models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='announcements')
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True)
    content=models.TextField()
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)

class GroupInvitation(models.Model):
    """邀请和审核"""
    STATUS_CHOICES=(
        ('pending','Pending'),
        ('accepted','Accepted'),
        ('rejected','Rejected'),
    )
    group=models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='invitations')
    inviter=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='sent_invitations')
    invitee=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='received_invitations')
    status=models.CharField(max_length=10,choices=STATUS_CHOICES,default='pending')
    created_at=models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together=('group','invitee')

class MessageDeletion(models.Model):
    """记录用户删除的消息（仅对自己不可见）"""
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='deletions')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    deleted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('message', 'user')  # 每个用户对每条消息只能删除一次
        indexes=[
            models.Index(fields=['user','message']),
        ]

class OfflineMention(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='offline_mentions')
    message = models.ForeignKey(Message, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes=[
            models.Index(fields=['user','is_read']),
        ]