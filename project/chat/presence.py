"""WebSocket 连接计数：多标签页/多 Consumer 共享同一在线状态。"""

from django.core.cache import cache
from django.contrib.auth import get_user_model

from friends.services.friend_service import FriendService

PRESENCE_CONN_KEY = "presence:conn:{user_id}"


def _conn_key(user_id: int) -> str:
    return PRESENCE_CONN_KEY.format(user_id=user_id)


def mark_connected(user_id: int) -> bool:
    """用户新上线（首个连接）。返回是否从离线变为在线。"""
    key = _conn_key(user_id)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=None)
        count = 1
    return count == 1


def mark_disconnected(user_id: int) -> bool:
    """用户新下线（最后一个连接断开）。返回是否从在线变为离线。"""
    key = _conn_key(user_id)
    try:
        count = cache.decr(key)
    except ValueError:
        return False
    if count <= 0:
        cache.delete(key)
        return True
    return False


def is_user_online(user_id: int) -> bool:
    count = cache.get(_conn_key(user_id), 0)
    try:
        return int(count) > 0
    except (TypeError, ValueError):
        return False


def get_online_status_map(user_ids: list[int]) -> dict[int, str]:
    return {uid: ("online" if is_user_online(uid) else "offline") for uid in user_ids}


def get_friend_user_ids(user_id: int) -> list[int]:
    User = get_user_model()
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return []
    friends_data = FriendService.get_friends(user)
    return [item["user"].id for item in friends_data]


def notify_friends_presence_change(user_id: int, status: str) -> None:
    """向该用户的所有好友推送 presence_update（同步，供 Consumer 经 database_sync_to_async 调用）。"""
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer

    if status not in ("online", "offline"):
        return

    friend_ids = get_friend_user_ids(user_id)
    if not friend_ids:
        return

    channel_layer = get_channel_layer()
    payload = {"user_id": user_id, "status": status}
    for friend_id in friend_ids:
        async_to_sync(channel_layer.group_send)(
            f"user_{friend_id}",
            {
                "type": "presence_update",
                "payload": payload,
            },
        )
