"""经 Channels 向在线用户推送非聊天消息类事件（依赖 ChatConsumer 订阅 user_{id}）。"""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def broadcast_group_sync(member_user_ids: list[int], payload: dict) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    send = async_to_sync(channel_layer.group_send)
    for uid in dict.fromkeys(member_user_ids):
        send(
            f"user_{uid}",
            {
                "type": "group_sync",
                "payload": payload,
            },
        )
