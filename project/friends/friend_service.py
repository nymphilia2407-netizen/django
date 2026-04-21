from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q

from friends.models import Friendship
from chat.models import ChatRoom


class FriendService:

    # 1️⃣ 发送好友请求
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
                # 允许重新发送（覆盖旧记录）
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

    # 2️⃣ 接受好友请求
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

        # 防止重复创建 ChatRoom（关键优化）
        room = ChatRoom.objects.filter(
            members=friendship.from_user
        ).filter(
            members=friendship.to_user
        ).first()

        if not room:
            room = ChatRoom.objects.create()
            room.members.add(friendship.from_user, friendship.to_user)

        return friendship

    # 3️⃣ 拒绝好友请求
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

    # 4️⃣ 获取好友列表
    @staticmethod
    def get_friends(user: User):
        friendships = Friendship.objects.filter(
            Q(from_user=user) | Q(to_user=user),
            status='accepted'
        ).select_related('from_user', 'to_user')

        friends = []
        for f in friendships:
            if f.from_user == user:
                friends.append(f.to_user)
            else:
                friends.append(f.from_user)

        return friends

    # 5️⃣ 获取收到的请求
    @staticmethod
    def get_received_requests(user: User):
        return Friendship.objects.filter(
            to_user=user,
            status='pending'
        ).select_related('from_user')

    # 6️⃣ 获取发送的请求
    @staticmethod
    def get_sent_requests(user: User):
        return Friendship.objects.filter(
            from_user=user,
            status='pending'
        ).select_related('to_user')

    # 7️⃣ 删除好友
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

    # 8️⃣ 判断是否为好友（常用工具函数）
    @staticmethod
    def are_friends(user1: User, user2: User) -> bool:
        return Friendship.objects.filter(
            Q(from_user=user1, to_user=user2) |
            Q(from_user=user2, to_user=user1),
            status='accepted'
        ).exists()