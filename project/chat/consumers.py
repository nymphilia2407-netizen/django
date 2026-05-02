import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db import transaction
from django.utils import timezone

from .models import Message, Conversation, ConversationParticipant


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
            message_type = data.get("type")

            if message_type == "send_message":
                await self.handle_send_message(data.get("data"))
            elif message_type == "read_message":
                await self.handle_read_message(data.get("data"))
            elif message_type == "subscribe_room":
                await self.handle_subscribe_room(data.get("data"))
            else:
                await self.send_error("Unknown message type")
        except json.JSONDecodeError:
            await self.send_error("Invalid JSON")
        except Exception as e:
            await self.send_error(str(e))

    # 发送消息
    async def handle_send_message(self, data):
        conv_id = data.get("conversation_id")
        content = data.get("content")

        reply_to_id = data.get("reply_to_id")
        client_id = data.get("client_id")

        if not all([conv_id, content]):
            await self.send_error("Missing conversation_id or content")
            return

        # 禁言检查（仅群聊生效）
        muted = await self.is_user_muted(conv_id)
        if muted:
            await self.send_error("You are muted in this group")
            return

        message = await self.save_message(conv_id, content, reply_to_id)
        if not message:
            await self.send_error("Failed to save message or permission denied")
            return

        # 广播消息
        group_name = f"room_{conv_id}"
        await self.channel_layer.group_send(
            group_name,
            {
                "type": "chat_message",
                "message": {
                    "message_id": message.id,
                    "conversation_id": conv_id,
                    "sender": {
                        "user_id": self.user.id,
                        "username": self.user.username,
                        "avatar": getattr(self.user, "avatar", None) or "",
                    },
                    "content": message.content,
                    "timestamp": message.timestamp.isoformat(),
                    "reply_to": {
                        "message_id": message.reply_to.id,
                        "sender_username": message.reply_to.sender.username,
                        "content": message.reply_to.content
                    } if message.reply_to else None,
                    "client_id": client_id if client_id else None
                }
            }
        )

    async def handle_subscribe_room(self, data):
        """加入 room_<id>"""
        if not data:
            await self.send_error("Missing data")
            return

        try:
            conv_id = int(data.get("conversation_id"))
        except (TypeError, ValueError):
            await self.send_error("Invalid conversation_id")
            return

        allowed = await self.user_is_participant(conv_id)
        if not allowed:
            await self.send_error("Permission denied for this conversation")
            return

        group_name = f"room_{conv_id}"
        if group_name not in self.room_groups:
            await self.channel_layer.group_add(group_name, self.channel_name)
            self.room_groups.append(group_name)

        await self.send(text_data=json.dumps({
            "type": "room_subscribed",
            "data": {"conversation_id": conv_id},
        }))

    # 已读回执
    async def handle_read_message(self, data):
        conv_id = data.get("conversation_id")
        last_read_id = data.get("last_read_message_id")

        if not all([conv_id, last_read_id]):
            await self.send_error("Missing conversation_id or last_read_message_id")
            return

        await self.mark_as_read(conv_id, last_read_id)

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

    async def group_sync(self, event):
        await self.send(text_data=json.dumps({
            "type": "group_sync",
            "data": event.get("payload", {}),
        }))

    # 错误返回
    async def send_error(self, message):
        await self.send(text_data=json.dumps({
            "type": "error",
            "message": message
        }))

    # ======================
    # 数据库操作
    # ======================

    @database_sync_to_async
    def get_user_rooms(self):
        return list(
            ConversationParticipant.objects.filter(user=self.user)
            .values_list("conversation_id", flat=True)
        )

    @database_sync_to_async
    def user_is_participant(self, conv_id: int) -> bool:
        return ConversationParticipant.objects.filter(
            conversation_id=conv_id,
            user=self.user,
        ).exists()

    @database_sync_to_async
    def is_user_muted(self, conv_id: int) -> bool:
        """检查用户是否在群中被禁言"""
        try:
            participant = ConversationParticipant.objects.select_related("conversation").get(
                conversation_id=conv_id,
                user=self.user
            )
        except ConversationParticipant.DoesNotExist:
            return False

        # 只对群聊生效
        if not participant.conversation.is_group:
            return False

        if participant.muted_until and participant.muted_until > timezone.now():
            return True

        return False

    @database_sync_to_async
    @transaction.atomic
    def save_message(self, conv_id, content, reply_to_id):
        try:
            if not ConversationParticipant.objects.filter(conversation_id=conv_id, user=self.user).exists():
                return None

            conversation = Conversation.objects.get(id=conv_id)

            reply_to_msg = None
            if reply_to_id:
                try:
                    reply_to_msg = Message.objects.select_for_update().get(
                        id=reply_to_id,
                        conversation=conversation
                    )
                    reply_to_msg.reply_count += 1
                    reply_to_msg.save()
                except Message.DoesNotExist:
                    pass

            return Message.objects.create(
                conversation=conversation,
                sender=self.user,
                content=content,
                reply_to=reply_to_msg
            )
        except Conversation.DoesNotExist:
            return None

    @database_sync_to_async
    def mark_as_read(self, conv_id, last_message_id):
        ConversationParticipant.objects.filter(
            conversation_id=conv_id,
            user=self.user
        ).update(last_read_message_id=last_message_id)