from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from .models import Conversation,ConversationParticipant
from .ws_notify import broadcast_group_sync

User=get_user_model()

@receiver(pre_delete,sender=User)
def delete_owner_groups(sender,instance,**kwargs):
    # 查找该用户为群主的所有群聊
    owner_parts=ConversationParticipant.objects.filter(user=instance,role='owner')
    for part in owner_parts:
        conv=part.conversation
        # 记录成员ID用于广播
        member_ids=list(
            ConversationParticipant.objects.filter(conversation=conv).values_list('user_id',flat=True)
        )
        # 删除群聊
        conv.delete()
        # 推送实时通知
        broadcast_group_sync(
            member_ids,
            {
                "action":"group_dissolved",
                "conversation_id":conv.id,
            },
        )