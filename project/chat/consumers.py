import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Message, ChatRoom


class ChatConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        self.user = self.scope["user"]

        if not self.user.is_authenticated:
            await self.close()
            return

        # 每个用户一个收件箱
        self.group_name = f"user_{self.user.id}"

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        msg_type = data.get("type")
        handler = getattr(self, f"handle_{msg_type}", None)

        if handler:
            await handler(data.get("data", {}))

    # 发送消息
    async def handle_send_message(self, data):
        room_id = data.get("conversation_id")  # 兼容原 API 命名
        content = data.get("content")

        if not room_id or not content:
            return

        # 存数据库
        message = await self.save_message(room_id, content)

        if not message:
            return

        # 找接收者
        target_user_ids = await self.get_other_users(room_id)

        # 推送消息
        payload = {
            "id": message.id,
            "conversation_id": room_id,
            "sender_id": self.user.id,
            "content": message.content,
            "created_at": str(message.created_at)
        }

        for user_id in target_user_ids:
            await self.channel_layer.group_send(
                f"user_{user_id}",
                {
                    "type": "chat_message",
                    "message": payload
                }
            )

        # 也回显给自己
        await self.send(text_data=json.dumps({
            "type": "new_message",
            "data": payload
        }))

    # 推送到客户端
    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "new_message",
            "data": event["message"]
        }))

    # 数据库操作
    @database_sync_to_async
    def save_message(self, room_id, content):
        try:
            room = ChatRoom.objects.get(id=room_id)

            # ✅ 权限校验（关键）
            if not room.users.filter(id=self.user.id).exists():
                return None

            return Message.objects.create(
                room=room,
                sender=self.user,
                content=content
            )
        except ChatRoom.DoesNotExist:
            return None
        except Exception:
            return None

    @database_sync_to_async
    def get_other_users(self, room_id):
        try:
            room = ChatRoom.objects.get(id=room_id)

            return list(
                room.users
                .exclude(id=self.user.id)
                .values_list("id", flat=True)
            )
        except:
            return []