import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Message, ChatRoom

class ChatConsumer(AsyncWebsocketConsumer):

    # 连接建立
    async def connect(self):
        self.user = self.scope["user"]

        if not self.user.is_authenticated:
            await self.close()
            return

        # 用户级 group（私聊推送）
        self.user_group = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.user_group, self.channel_name)

        # 房间级 group（群聊/广播）
        self.room_groups = []
        room_ids = await self.get_user_rooms()

        for room_id in room_ids:
            group_name = f"room_{room_id}"
            self.room_groups.append(group_name)

            await self.channel_layer.group_add(
                group_name,
                self.channel_name
            )

        await self.accept()

        # 初始化推送
        await self.send(text_data=json.dumps({
            "type": "init",
            "data": {
                "message": "connected"
            }
        }))

    # 断开连接
    async def disconnect(self, close_code):
        if hasattr(self, "user_group"):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

        for group in getattr(self, "room_groups", []):
            await self.channel_layer.group_discard(group, self.channel_name)

    # 收消息入口
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except:
            return

        msg_type = data.get("type")
        handler = getattr(self, f"handle_{msg_type}", None)

        if handler:
            await handler(data.get("data", {}))
        else:
            await self.send_error("Unknown message type")

    # 发送消息
    async def handle_send_message(self, data):
        room_id = data.get("conversation_id")
        content = data.get("content")
        client_id = data.get("client_id")  # 可选的客户端临时 id，用于前端乐观更新对齐

        if not room_id or not content:
            await self.send_error("Invalid parameters")
            return

        message = await self.save_message(room_id, content)

        if not message:
            await self.send_error("Permission denied")
            return

        payload = {
            "id": message.id,
            "conversation_id": room_id,
            "sender_id": self.user.id,
            "sender_username": self.user.username,
            "sender_avatar": getattr(self.user, "avatar", "") or "",
            "content": message.content,
            "created_at": message.created_at.isoformat(),
        }

        # 如果前端提供了 client_id，回传以便前端替换临时消息
        if client_id:
            payload["client_id"] = client_id

        # 房间广播
        await self.channel_layer.group_send(
            f"room_{room_id}",
            {
                "type": "chat_message",
                "message": payload
            }
        )

    # 已读回执
    async def handle_read_message(self, data):
        room_id = data.get("conversation_id")
        last_message_id = data.get("last_message_id")

        if not room_id or not last_message_id:
            await self.send_error("Invalid parameters")
            return

        await self.mark_as_read(room_id, last_message_id)
        # 广播已读回执给房间内其他成员
        await self.channel_layer.group_send(
            f"room_{room_id}",
            {
                "type": "message_read",
                "data": {
                    "conversation_id": room_id,
                    "reader_id": self.user.id,
                    "last_message_id": last_message_id,
                }
            }
        )

    # 推送到客户端
    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "new_message",
            "data": event["message"]
        }))

    async def message_read(self, event):
        await self.send(text_data=json.dumps({
            "type": "read_receipt",
            "data": event.get("data", {})
        }))

    # 错误返回
    async def send_error(self, message):
        await self.send(text_data=json.dumps({
            "type": "error",
            "message": message
        }))

    # 数据库操作
    @database_sync_to_async
    def get_user_rooms(self):
        return list(
            self.user.chatrooms.values_list("id", flat=True)
        )

    @database_sync_to_async
    def save_message(self, room_id, content):
        try:
            room = ChatRoom.objects.get(id=room_id)

            if not room.users.filter(id=self.user.id).exists():
                return None

            return Message.objects.create(
                room=room,
                sender=self.user,
                content=content
            )
        except:
            return None

    @database_sync_to_async
    def mark_as_read(self, room_id, last_message_id):
        Message.objects.filter(
            room_id=room_id,
            id__lte=last_message_id
        ).exclude(sender=self.user).update(is_read=True)