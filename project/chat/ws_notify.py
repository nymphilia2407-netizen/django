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

def broadcast_friend_request(to_user_ids: list[int], payload: dict) -> None:
    """
    向指定的用户列表发送好友请求通知
    to_user_ids: 接收通知的用户 ID 列表
    payload: 包含 request_id, from_user_id, from_username 的字典
    """
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    send = async_to_sync(channel_layer.group_send)
    for uid in dict.fromkeys(to_user_ids):
        send(
            f"user_{uid}",
            {
                "type": "friend_request.notification",  # 事件类型，会调用 ChatConsumer 中对应的方法
                "payload": payload,
            },
        )