import json
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from friends.models import Friendship
from chat.models import Conversation
from chat.models import ConversationParticipant

User = get_user_model()

class FriendService:

    @staticmethod
    @transaction.atomic
    def send_request(from_user, to_user):
        if from_user == to_user:
            raise ValueError("不能添加自己为好友")

        existing = Friendship.objects.select_for_update().filter(
            Q(from_user=from_user, to_user=to_user) |
            Q(from_user=to_user, to_user=from_user)
        ).first()

        if existing:
            if existing.status == 'pending':
                if existing.to_user == from_user:
                    existing.status = 'accepted'
                    existing.save()
                    return existing
                else:
                    raise ValueError("请求已存在")
            elif existing.status == 'accepted':
                raise ValueError("已经是好友")
            elif existing.status == 'rejected':
                existing.status = 'pending'
                existing.save()
                return existing

        return Friendship.objects.create(
            from_user=from_user,
            to_user=to_user,
            status='pending'
        )

    @staticmethod
    @transaction.atomic
    def accept_request(request_id, user):
        try:
            friendship = Friendship.objects.select_for_update().get(
                id=request_id,
                to_user=user
            )
        except Friendship.DoesNotExist:
            raise ValueError("请求不存在")

        if friendship.status != 'pending':
            raise ValueError("请求状态错误")

        friendship.status = 'accepted'
        friendship.save()

        room = Conversation.objects.filter(
            is_group=False
        ).filter(
            participants__user=friendship.from_user
        ).filter(
            participants__user=friendship.to_user
        ).first()

        if not room:
            room = Conversation.objects.create(is_group=False)
            ConversationParticipant.objects.get_or_create(conversation=room, user=friendship.from_user)
            ConversationParticipant.objects.get_or_create(conversation=room, user=friendship.to_user)

        return friendship

    @staticmethod
    @transaction.atomic
    def reject_request(request_id, user):
        try:
            friendship = Friendship.objects.get(
                id=request_id,
                to_user=user
            )
        except Friendship.DoesNotExist:
            raise ValueError("请求不存在")

        if friendship.status != 'pending':
            raise ValueError("请求状态错误")

        friendship.status = 'rejected'
        friendship.save()

        return friendship

    @staticmethod
    def get_friends(user):
        friendships = Friendship.objects.filter(
            Q(from_user=user) | Q(to_user=user),
            status='accepted'
        ).select_related('from_user', 'to_user')

        friends_data = []
        for f in friendships:
            if f.from_user == user:
                friends_data.append({
                    "user": f.to_user,
                    "tag": f.from_user_tag          # 修改点：键名和字段名
                })
            else:
                friends_data.append({
                    "user": f.from_user,
                    "tag": f.to_user_tag            # 修改点：键名和字段名
                })
        return friends_data

    @staticmethod
    def change_group_name(user, friend_id, tag):    # 参数名改为 tag
        friendship = Friendship.objects.filter(
            status='accepted'
        ).filter(
            Q(from_user=user, to_user_id=friend_id) |
            Q(from_user_id=friend_id, to_user=user)
        ).first()

        if not friendship:
            raise ValueError("好友关系不存在")

        if friendship.from_user == user:
            friendship.from_user_tag = tag          # 字段名改为 from_user_tag
        else:
            friendship.to_user_tag = tag            # 字段名改为 to_user_tag

        friendship.save()
        return True

    @staticmethod
    def get_received_requests(user):
        return Friendship.objects.filter(
            to_user=user,
            status='pending'
        ).select_related('from_user')

    @staticmethod
    def get_sent_requests(user):
        return Friendship.objects.filter(
            from_user=user,
            status='pending'
        ).select_related('to_user')

    @staticmethod
    @transaction.atomic
    def delete_friend(user, other_user):
        friendship = Friendship.objects.filter(
            status='accepted'
        ).filter(
            Q(from_user=user, to_user=other_user) |
            Q(from_user=other_user, to_user=user)
        ).first()

        if not friendship:
            raise ValueError("好友关系不存在")

        friendship.delete()
        return True

    @staticmethod
    def are_friends(user1, user2):
        return Friendship.objects.filter(
            Q(from_user=user1, to_user=user2) |
            Q(from_user=user2, to_user=user1),
            status='accepted'
        ).exists()

    @staticmethod
    def get_friend_ids(user):
        """一次查询返回当前用户的所有好友 ID 集合，用于批量校验。"""
        friendships = Friendship.objects.filter(
            Q(from_user=user) | Q(to_user=user),
            status='accepted',
        ).values_list('from_user_id', 'to_user_id')
        friend_ids = set()
        uid = user.id
        for from_id, to_id in friendships:
            friend_ids.add(to_id if from_id == uid else from_id)
        return friend_ids