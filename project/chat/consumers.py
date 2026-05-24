import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db import transaction
from django.utils import timezone

from .avatar_payload import compact_inline_avatar
from .models import Message, Conversation, ConversationParticipant
from .presence import mark_connected, mark_disconnected, notify_friends_presence_change
from friends.services.friend_service import FriendService
from utils.utils_encrypt import encrypt_message, decrypt_message   # 新增导入


class ChatConsumer(AsyncWebsocketConsumer):

    # 连接建立
    async def connect(self):
        self.user = self.scope["user"]

        if not self.user.is_authenticated:
            await self.close()
            return

        # 用户级 group（私聊推送、@ 提醒、好友请求）
        self.user_group = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.user_group, self.channel_name)

        # 房间级 group 改为 lazy：客户端 subscribe_room 时再加入，避免连接时订阅全部会话
        self.room_groups = []

        await self.accept()

        went_online = await database_sync_to_async(mark_connected)(self.user.id)
        if went_online:
            await database_sync_to_async(notify_friends_presence_change)(self.user.id, "online")

        await self.send(text_data=json.dumps({
            "type": "init",
            "data": {
                "message": "connected"
            }
        }))

    async def disconnect(self, close_code):
        if hasattr(self, "user_group"):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

        for group in getattr(self, "room_groups", []):
            await self.channel_layer.group_discard(group, self.channel_name)

        if getattr(self, "user", None) and self.user.is_authenticated:
            went_offline = await database_sync_to_async(mark_disconnected)(self.user.id)
            if went_offline:
                await database_sync_to_async(notify_friends_presence_change)(self.user.id, "offline")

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
            elif message_type == "unsubscribe_room":
                await self.handle_unsubscribe_room(data.get("data"))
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
        mentioned_user_ids = data.get("mentioned_user_ids", [])   # 新增：被@的用户ID列表

        if not all([conv_id, content]):
            await self.send_error("Missing conversation_id or content")
            return

        # 禁言检查（仅群聊生效）
        muted = await self.is_user_muted(conv_id)
        if muted:
            await self.send_error("You are muted in this group")
            return

        # 私聊会话的好友关系校验
        is_friend_allowed = await self.check_private_chat_friendship(conv_id)
        if not is_friend_allowed:
            await self.send_error("You are not friends with the other user. Cannot send message.")
            return

        # 保存消息（传入 mentioned_user_ids）
        message, reply_to_data = await self.save_message(conv_id, content, reply_to_id, mentioned_user_ids)
        if not message:
            await self.send_error("Failed to save message or permission denied")
            return

        # 处理被@的用户：发送实时提醒 + 记录离线提醒
        if mentioned_user_ids:
            # 获取当前会话所有成员ID（用于验证，可选）
            participants = await self.get_conversation_participants(conv_id)
            for uid in set(mentioned_user_ids):
                if uid == self.user.id:
                    continue  # 不发给自己
                # 1. 尝试发送实时提醒（如果用户在线，会通过 user_{uid} 组收到）
                await self.channel_layer.group_send(
                    f"user_{uid}",
                    {
                        "type": "mention_notification",
                        "payload": {
                            "message_id": message.id,
                            "conversation_id": conv_id,
                            "from_user_id": self.user.id,
                            "from_username": self.user.username,
                            "content_preview": decrypt_message(message.content)[:50],
                            "timestamp": message.timestamp.isoformat(),
                            "mentioned_users": mentioned_user_ids,
                        }
                    }
                )
                # 2. 记录离线提醒（即使用户在线也记录，登录时拉取未读的@提醒）
                await self.save_offline_mention(uid, message)

        sender_payload = {
            "user_id": self.user.id,
            "username": self.user.username,
        }
        sender_avatar = compact_inline_avatar(self.user)
        if sender_avatar:
            sender_payload["avatar"] = sender_avatar

        # 广播消息（增加 mentioned_users 字段）
        group_name = f"room_{conv_id}"
        await self.channel_layer.group_send(
            group_name,
            {
                "type": "chat_message",
                "message": {
                    "message_id": message.id,
                    "conversation_id": conv_id,
                    "sender": sender_payload,
                    "content": decrypt_message(message.content),
                    "timestamp": message.timestamp.isoformat(),
                    "reply_to": reply_to_data,
                    "client_id": client_id if client_id else None,
                    "mentioned_users": mentioned_user_ids,   # 新增：让群内所有人知道谁被@了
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

    async def handle_unsubscribe_room(self, data):
        """离开 room_<id>，减少 channel layer 订阅数"""
        if not data:
            return

        try:
            conv_id = int(data.get("conversation_id"))
        except (TypeError, ValueError):
            return

        group_name = f"room_{conv_id}"
        if group_name in self.room_groups:
            await self.channel_layer.group_discard(group_name, self.channel_name)
            self.room_groups.remove(group_name)

        await self.send(text_data=json.dumps({
            "type": "room_unsubscribed",
            "data": {"conversation_id": conv_id},
        }))

    async def handle_read_message(self, data):
        conv_id = data.get("conversation_id")
        last_read_id = data.get("last_read_message_id")

        if not all([conv_id, last_read_id]):
            await self.send_error("Missing conversation_id or last_read_message_id")
            return

        await self.mark_as_read(conv_id, last_read_id)

    # 推送到客户端
    async def chat_message(self, event):
        # event["message"] 已经是解密后的明文，直接发送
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

    async def send_error(self, message):
        await self.send(text_data=json.dumps({
            "type": "error",
            "message": message
        }))

    async def friend_request_notification(self, event):
        """处理好友请求通知，转发给客户端"""
        await self.send(text_data=json.dumps({
            "type": "friend_request",
            "data": event.get("payload", {})
        }))

    async def mention_notification(self, event):
        """发送 @ 提醒给客户端"""
        await self.send(text_data=json.dumps({
            "type": "mention",
            "data": event.get("payload", {})
        }))

    async def presence_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "presence_update",
            "data": event.get("payload", {}),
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
        try:
            participant = ConversationParticipant.objects.select_related("conversation").get(
                conversation_id=conv_id,
                user=self.user
            )
        except ConversationParticipant.DoesNotExist:
            return False

        if not participant.conversation.is_group:
            return False

        if participant.muted_until and participant.muted_until > timezone.now():
            return True
        return False

    @database_sync_to_async
    def check_private_chat_friendship(self, conv_id: int) -> bool:
        """
        对于私聊会话，检查当前用户与对方是否为好友。
        如果不是好友，返回 False，阻止发送消息。
        群聊直接放行。
        """
        try:
            conversation = Conversation.objects.get(id=conv_id)
        except Conversation.DoesNotExist:
            return False

        # 群聊不需要好友检查
        if conversation.is_group:
            return True

        # 私聊：获取对方用户
        participants = list(conversation.participants.exclude(user=self.user).select_related('user'))
        if not participants:
            # 没有对方（异常情况），不允许发送
            return False
        other_user = participants[0].user

        # 调用好友服务检查是否为好友
        return FriendService.are_friends(self.user, other_user)

    @database_sync_to_async
    @transaction.atomic
    def save_message(self, conv_id, content, reply_to_id, mentioned_user_ids):
        try:
            if not ConversationParticipant.objects.filter(conversation_id=conv_id, user=self.user).exists():
                return None, None

            conversation = Conversation.objects.get(id=conv_id)

            reply_to_msg = None
            reply_to_data = None
            if reply_to_id:
                try:
                    reply_to_msg = Message.objects.select_for_update().get(
                        id=reply_to_id,
                        conversation=conversation
                    )
                    reply_to_msg.reply_count += 1
                    reply_to_msg.save()
                    reply_to_data = {
                        'message_id': reply_to_msg.id,
                        'sender_username': reply_to_msg.sender.username,
                        'content': decrypt_message(reply_to_msg.content),
                        'reply_count': reply_to_msg.reply_count,
                    }
                except Message.DoesNotExist:
                    pass

            # 加密消息内容
            encrypted_content = encrypt_message(content)

            message = Message.objects.create(
                conversation=conversation,
                sender=self.user,
                content=encrypted_content,
                content_search=content,
                reply_to=reply_to_msg,
                mentioned_users=mentioned_user_ids
            )
            return message, reply_to_data
        except Conversation.DoesNotExist:
            return None, None
        
    @database_sync_to_async
    def save_offline_mention(self, user_id, message):
        from .models import OfflineMention
        OfflineMention.objects.get_or_create(user_id=user_id, message=message)

    @database_sync_to_async
    def get_conversation_participants(self, conv_id):
        return list(ConversationParticipant.objects.filter(conversation_id=conv_id).values_list('user_id', flat=True))

    @database_sync_to_async
    def mark_as_read(self, conv_id, last_message_id):
        ConversationParticipant.objects.filter(
            conversation_id=conv_id,
            user=self.user
        ).update(last_read_message_id=last_message_id)

class FriendNotificationConsumer(AsyncWebsocketConsumer):
    """
    专门用于接收好友请求通知的 WebSocket 消费者
    前端连接地址: ws://domain/ws/friend-notifications/?token=<JWT>
    """

    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or self.user.is_anonymous:
            await self.close()
            return

        # 加入用户个人组（与 ChatConsumer 使用相同的组名）
        self.user_group = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.user_group, self.channel_name)
        await self.accept()

        went_online = await database_sync_to_async(mark_connected)(self.user.id)
        if went_online:
            await database_sync_to_async(notify_friends_presence_change)(self.user.id, "online")

    async def disconnect(self, close_code):
        if hasattr(self, "user_group"):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

        if getattr(self, "user", None) and not self.user.is_anonymous:
            went_offline = await database_sync_to_async(mark_disconnected)(self.user.id)
            if went_offline:
                await database_sync_to_async(notify_friends_presence_change)(self.user.id, "offline")

    async def presence_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "presence_update",
            "data": event.get("payload", {}),
        }))

    async def friend_request_notification(self, event):
        """
        接收来自 group_send 的 friend_request.notification 事件，
        将其转换为客户端需要的格式并发送。
        """
        await self.send(text_data=json.dumps({
            "type": "friend_request",
            "data": event.get("payload", {})
        }))