from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q

from friends.models import Friendship
from chat.models import Conversation 

class FriendService:

    @staticmethod
    def send_request(from_user: User, to_user: User):
        if from_user == to_user:
            raise ValueError("不能添加自己为好友")

        existing = Friendship.objects.filter(
            Q(from_user=from_user, to_user=to_user) |
            Q(from_user=to_user, to_user=from_user)
        ).first()

        if existing:
            if existing.status == 'pending':
                raise ValueError("请求已存在")
            elif existing.status == 'accepted':
                raise ValueError("已经是好友")
            elif existing.status == 'rejected':
                existing.from_user = from_user
                existing.to_user = to_user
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
    def accept_request(request_id: int, user: User):
        friendship = Friendship.objects.select_for_update().get(
            id=request_id,
            to_user=user
        )

        if friendship.status != 'pending':
            raise ValueError("请求状态错误")

        friendship.status = 'accepted'
        friendship.save()

        # 检查是否已存在私聊房间
        room = Conversation.objects.filter(  # Changed from ChatRoom
            is_group=False
        ).filter(
            users=friendship.from_user
        ).filter(
            users=friendship.to_user
        ).first()

        # 如果不存在，则创建
        if not room:
            room = Conversation.objects.create(is_group=False)  # Changed from ChatRoom
            room.users.add(friendship.from_user, friendship.to_user)

        return friendship

    @staticmethod
    def reject_request(request_id: int, user: User):
        friendship = Friendship.objects.get(
            id=request_id,
            to_user=user
        )

        if friendship.status != 'pending':
            raise ValueError("请求状态错误")

        friendship.status = 'rejected'
        friendship.save()

        return friendship

    @staticmethod
    def get_friends(user: User):
        friendships = Friendship.objects.filter(
            Q(from_user=user) | Q(to_user=user),
            status='accepted'
        ).select_related('from_user', 'to_user')

        friends_data = []
        for f in friendships:
            if f.from_user == user:
                friends_data.append({
                    "user": f.to_user,
                    "group_name": f.from_user_group
                })
            else:
                friends_data.append({
                    "user": f.from_user,
                    "group_name": f.to_user_group
                })

        return friends_data

    @staticmethod
    def change_group_name(user: User, friend_id: int, new_group_name: str):
        friendship = Friendship.objects.filter(
            status='accepted'
        ).filter(
            Q(from_user=user, to_user_id=friend_id) |
            Q(from_user_id=friend_id, to_user=user)
        ).first()

        if not friendship:
            raise ValueError("好友关系不存在")
            
        if friendship.from_user == user:
            friendship.from_user_group = new_group_name
        else:
            friendship.to_user_group = new_group_name
            
        friendship.save()
        return True

    @staticmethod
    def get_received_requests(user: User):
        return Friendship.objects.filter(
            to_user=user,
            status='pending'
        ).select_related('from_user')

    @staticmethod
    def get_sent_requests(user: User):
        return Friendship.objects.filter(
            from_user=user,
            status='pending'
        ).select_related('to_user')

    @staticmethod
    def delete_friend(user: User, other_user: User):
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
    def are_friends(user1: User, user2: User) -> bool:
        return Friendship.objects.filter(
            Q(from_user=user1, to_user=user2) |
            Q(from_user=user2, to_user=user1),
            status='accepted'
        ).exists()
