import json
from functools import wraps
from typing import List, Tuple, Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.core.cache import cache

from chat.models import Conversation, ConversationParticipant, GroupAnnouncement
from friends.services.friend_service import FriendService
from utils.utils_jwt import check_jwt_token
from utils.utils_request import BAD_METHOD, request_failed, request_success

User = get_user_model()

MAX_GROUP_AVATAR_LEN = 6 * 1024 * 1024
CLIENT_REQUEST_ID_TTL = 120


# ---------------- JWT ----------------
def jwt_required(view_func):
    @wraps(view_func)
    def wrapper(request: HttpRequest, *args, **kwargs):
        auth_header = request.headers.get('Authorization')

        if not auth_header or not auth_header.startswith('Bearer '):
            return request_failed(2, 'Invalid Authorization header', 401)

        token = auth_header.split(' ')[1]
        payload = check_jwt_token(token)

        if payload is None:
            return request_failed(2, 'Invalid or expired JWT', 401)

        try:
            request.user = User.objects.get(id=payload['user_id'])
        except User.DoesNotExist:
            return request_failed(3, 'User not found', 403)

        return view_func(request, *args, **kwargs)

    return wrapper


# ---------------- JSON 解析 ----------------
def parse_request_json(request: HttpRequest) -> dict:
    if not request.body:
        return {}

    try:
        return json.loads(request.body.decode('utf-8'))
    except Exception:
        raise ValueError("Invalid JSON")


# ---------------- 序列化 ----------------
def serialize_group(conv: Conversation) -> dict:
    members = list(conv.participants.all())

    return {
        'conversation_id': conv.id,
        'group_name': conv.name or f'群聊 {conv.id}',
        'avatar': conv.avatar or '',
        'owner_id': next((m.user_id for m in members if m.role == 'owner'), None),
        'member_count': len(members),
        'created_at': conv.created_at.isoformat(),
    }


def serialize_group_detail(conv: Conversation, current_user_id: int) -> dict:
    from django.utils import timezone

    members = conv.participants.select_related('user')

    return {
        **serialize_group(conv),
        'members': [
            {
                'user_id': m.user.id,
                'username': m.user.username,
                'avatar': getattr(m.user, 'avatar', '') or '',
                'role': m.role,
                'is_owner': m.role == 'owner',
                'is_self': m.user.id == current_user_id,
                'muted_until': m.muted_until.isoformat() if m.muted_until else None,
                'is_muted': (m.muted_until is not None and m.muted_until > timezone.now())
            }
            for m in members
        ],
        'announcements': [
            {
                'id': a.id,
                'author_id': a.author_id,
                'author_username': a.author.username if a.author else 'Unknown',
                'content': a.content,
                'created_at': a.created_at.isoformat(),
            }
            for a in GroupAnnouncement.objects.filter(conversation=conv).order_by('-created_at')
        ],
    }


# ---------------- 校验 ----------------
def validate_member_ids(owner: Any, member_ids: List[int]) -> Tuple[bool, str, List[Any]]:

    unique_ids = list(dict.fromkeys(member_ids))

    if len(unique_ids) == 0:
        return False, 'member_ids 至少包含一位好友', []

    members = list(User.objects.filter(id__in=unique_ids))
    if len(members) != len(unique_ids):
        return False, 'member_ids 中包含不存在的用户', []

    if any(u.id == owner.id for u in members):
        return False, 'member_ids 不应包含自己', []

    # 避免 N+1
    friend_ids = set(FriendService.get_friend_ids(owner))

    for m in members:
        if m.id not in friend_ids:
            return False, f'{m.username} 不是你的好友', []

    return True, '', members


# ---------------- API ----------------
@csrf_exempt
@jwt_required
def groups_view(request: HttpRequest):

    if request.method == 'GET':
        convs = (
            Conversation.objects
            .filter(is_group=True, participants__user=request.user)
            .prefetch_related('participants')
            .distinct()
            .order_by('-created_at')
        )

        return request_success(data=[serialize_group(c) for c in convs])

    if request.method != 'POST':
        return BAD_METHOD

    try:
        payload = parse_request_json(request)
    except ValueError:
        return request_failed(-2, "Invalid JSON", 400)

    group_name = str(payload.get('group_name', '')).strip()
    member_ids = payload.get('member_ids', [])

    if not group_name:
        return request_failed(-2, 'group_name 不能为空', 400)

    if not isinstance(member_ids, list) or not all(isinstance(i, int) for i in member_ids):
        return request_failed(-2, 'member_ids 必须是整型数组', 400)

    is_valid, msg, members = validate_member_ids(request.user, member_ids)
    if not is_valid:
        return request_failed(-2, msg, 400)

    # -------- 幂等 --------
    client_request_id = payload.get("client_request_id")
    cache_key = None

    if client_request_id:
        cache_key = f"grp_create:{request.user.id}:{client_request_id}"
        cached = cache.get(cache_key)
        if cached:
            conv = Conversation.objects.filter(id=cached, is_group=True).first()
            if conv:
                return request_success(data=serialize_group(conv))

    avatar = payload.get('avatar') or ''
    if avatar and (not isinstance(avatar, str) or len(avatar) > MAX_GROUP_AVATAR_LEN):
        return request_failed(-2, 'Invalid avatar', 400)

    # -------- 创建 --------
    with transaction.atomic():
        conv = Conversation.objects.create(
            is_group=True,
            name=group_name,
            avatar=avatar,
        )

        # owner
        ConversationParticipant.objects.create(
            conversation=conv,
            user=request.user,
            role='owner'
        )

        # members
        for u in members:
            ConversationParticipant.objects.create(
                conversation=conv,
                user=u,
                role='member'
            )

    if cache_key:
        cache.set(cache_key, conv.id, CLIENT_REQUEST_ID_TTL)

    return request_success(data=serialize_group(conv))


@csrf_exempt
@jwt_required
def group_detail(request: HttpRequest, group_id: int):

    if request.method != 'GET':
        return BAD_METHOD

    conv = get_object_or_404(Conversation, id=group_id, is_group=True)

    if not ConversationParticipant.objects.filter(conversation=conv, user=request.user).exists():
        return request_failed(3, 'not allowed', 403)

    return request_success(data=serialize_group_detail(conv, request.user.id))


@csrf_exempt
@jwt_required
def leave_group(request: HttpRequest, group_id: int):

    if request.method != 'DELETE':
        return BAD_METHOD

    try:
        part = ConversationParticipant.objects.get(conversation_id=group_id, user=request.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(3, 'not allowed', 403)

    if part.role == 'owner':
        return request_failed(-3, '群主不能直接退群，请先转让群主', 400)

    part.delete()
    return request_success(data={'conversation_id': group_id})