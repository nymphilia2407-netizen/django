from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from .models import Conversation,ConversationParticipant
from .ws_notify import broadcast_group_sync

User=get_user_model()

@receiver(pre_delete,sender=User)
def delete_user_cleanup(sender,instance,**kwargs):
    # 1. 查找该用户为群主的所有群聊并解散
    owner_parts=ConversationParticipant.objects.filter(user=instance,role='owner')
    for part in owner_parts:
        conv=part.conversation
        member_ids=list(
            ConversationParticipant.objects.filter(conversation=conv).values_list('user_id',flat=True)
        )
        conv.delete()
        broadcast_group_sync(
            member_ids,
            {
                "action":"group_dissolved",
                "conversation_id":conv.id,
            },
        )

    # 2. 清理被删除用户的所有私聊会话
    private_parts = ConversationParticipant.objects.filter(
        user=instance, conversation__is_group=False
    ).select_related('conversation')
    for part in private_parts:
        conv = part.conversation
        other_ids = list(
            ConversationParticipant.objects.filter(conversation=conv)
            .exclude(user=instance).values_list('user_id', flat=True)
        )
        conv.delete()
        if other_ids:
            broadcast_group_sync(
                other_ids,
                {
                    "action": "friend_deleted",
                    "conversation_id": conv.id,
                },
            )