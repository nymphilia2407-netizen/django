from django.db import models
from django.conf import settings

User = settings.AUTH_USER_MODEL

class ChatRoom(models.Model):
    # 原有字段
    users = models.ManyToManyField(User, related_name="chatrooms")
    # 新增字段
    created_at = models.DateTimeField(auto_now_add=True)
    # 可选：用于区分私聊 / 群聊
    is_group = models.BooleanField(default=False)
    def __str__(self):
        return f"ChatRoom {self.id}"


class Message(models.Model):
    # 原有字段
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    # 新增核心字段
    sender = models.ForeignKey(User, on_delete=models.CASCADE)
    content = models.TextField()
    # 时间
    created_at = models.DateTimeField(auto_now_add=True)
    # 已读状态（后续扩展用）
    is_read = models.BooleanField(default=False)
    def __str__(self):
        return f"Message {self.id} from {self.sender}"