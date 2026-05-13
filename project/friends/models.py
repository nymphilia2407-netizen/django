from django.db import models
from django.conf import settings
from django.db.models import Q, F

class Friendship(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    )

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_requests'
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_requests'
    )

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')

    # 分组字段 → 改名为 tag (避免与群聊 group 混淆)
    from_user_tag = models.CharField(max_length=50, default="默认分组")
    to_user_tag = models.CharField(max_length=50, default="默认分组")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # 禁止自己加自己
            models.CheckConstraint(
                check=~Q(from_user=F('to_user')),
                name='prevent_self_friendship'
            ),
            # 防止 A→B 和 B→A 同时存在
            models.UniqueConstraint(
                fields=['from_user', 'to_user'],
                name='unique_friendship_pair'
            ),
        ]
        indexes = [
            models.Index(fields=['from_user', 'status']),
            models.Index(fields=['to_user', 'status']),
        ]

    def __str__(self):
        return f"{self.from_user} -> {self.to_user} ({self.status})"