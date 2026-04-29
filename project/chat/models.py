from django.db import models
from django.conf import settings


class ChatRoom(models.Model):
    # 用户关系（直接用 settings.AUTH_USER_MODEL，不要中间变量）
    users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="chatrooms"
    )

    # 创建时间
    created_at = models.DateTimeField(auto_now_add=True)

    # 是否群聊
    is_group = models.BooleanField(default=False)

    def __str__(self):
        return f"ChatRoom {self.id}"


class Message(models.Model):
    # 所属聊天室
    room = models.ForeignKey(
        ChatRoom,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    # 发送者
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages"
    )

    # 内容
    content = models.TextField()

    # 时间
    created_at = models.DateTimeField(auto_now_add=True)

    # 是否已读
    is_read = models.BooleanField(default=False)

    def __str__(self):
        return f"Message {self.id} from {self.sender}"