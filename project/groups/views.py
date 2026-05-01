import json
from functools import wraps

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt

from chat.models import ChatRoom
from friends.services.friend_service import FriendService
from utils.utils_jwt import check_jwt_token
from utils.utils_request import BAD_METHOD, request_failed, request_success

User = get_user_model()

# 与 users 头像一致：data URL 长度上限（约对应 4MB 原图 Base64）
MAX_GROUP_AVATAR_LEN = 6 * 1024 * 1024


def jwt_required(view_func):
    @wraps(view_func)
    def wrapper(request: HttpRequest, *args, **kwargs):
        auth_header = request.headers.get('Authorization')

        if not auth_header:
            return request_failed(2, 'Authorization header missing', 401)

        payload = check_jwt_token(auth_header)
        if payload is None:
            return request_failed(2, 'Invalid or expired JWT', 401)

        try:
            request.user = User.objects.get(id=payload['user_id'])
        except User.DoesNotExist:
            return request_failed(3, 'User not found', 403)

        return view_func(request, *args, **kwargs)

    return wrapper


def parse_request_json(request: HttpRequest) -> dict:
    if not request.body:
        return {}

    try:
        return json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def serialize_group(room: ChatRoom) -> dict:
    return {
        'room_id': room.id,
        'group_name': room.name or f'群聊 {room.id}',
        'avatar': room.avatar or '',
        'owner_id': room.owner_id,
        'member_count': room.users.count(),
        'created_at': room.created_at.isoformat(),
    }


def serialize_group_detail(room: ChatRoom, current_user_id: int) -> dict:
    members = room.users.all().values('id', 'username', 'avatar')

    return {
        **serialize_group(room),
        'members': [
            {
                'user_id': member['id'],
                'username': member['username'],
                'avatar': member['avatar'] or '',
                'is_owner': member['id'] == room.owner_id,
                'is_self': member['id'] == current_user_id,
            }
            for member in members
        ],
        'announcements': [],
    }


def validate_member_ids(owner: User, member_ids: list[int]) -> tuple[bool, str, list[User]]:
    unique_member_ids = list(dict.fromkeys(member_ids))

    if len(unique_member_ids) == 0:
        return False, 'member_ids 至少包含一位好友', []

    members = list(User.objects.filter(id__in=unique_member_ids))
    if len(members) != len(unique_member_ids):
        return False, 'member_ids 中包含不存在的用户', []

    if any(member.id == owner.id for member in members):
        return False, 'member_ids 不应包含自己', []

    for member in members:
        if not FriendService.are_friends(owner, member):
            return False, f'{member.username} 不是你的好友，不能拉入群聊', []

    return True, '', members


@csrf_exempt
@jwt_required
def groups_view(request: HttpRequest):
    if request.method == 'GET':
        rooms = (
            ChatRoom.objects
            .filter(is_group=True, users=request.user)
            .select_related('owner')
            .prefetch_related('users')
            .order_by('-created_at')
        )
        return request_success(data=[serialize_group(room) for room in rooms])

    if request.method != 'POST':
        return BAD_METHOD

    payload = parse_request_json(request)
    group_name = str(payload.get('group_name', '')).strip()
    member_ids = payload.get('member_ids', [])

    if not group_name:
        return request_failed(-2, 'group_name 不能为空', 400)

    if not isinstance(member_ids, list) or not all(isinstance(item, int) for item in member_ids):
        return request_failed(-2, 'member_ids 必须是整型数组', 400)

    is_valid, message, members = validate_member_ids(request.user, member_ids)
    if not is_valid:
        return request_failed(-2, message, 400)

    avatar_raw = payload.get('avatar')
    if avatar_raw is not None:
        if not isinstance(avatar_raw, str):
            return request_failed(-2, 'avatar 须为字符串', 400)
        if len(avatar_raw) > MAX_GROUP_AVATAR_LEN:
            return request_failed(-2, 'Avatar data too large', 400)
        group_avatar = avatar_raw
    else:
        group_avatar = ''

    with transaction.atomic():
        room = ChatRoom.objects.create(
            is_group=True,
            name=group_name,
            avatar=group_avatar,
            owner=request.user,
        )
        room.users.add(request.user, *members)

    return request_success(data=serialize_group(room))


@csrf_exempt
@jwt_required
def group_detail(request: HttpRequest, room_id: int):
    if request.method != 'GET':
        return BAD_METHOD

    room = get_object_or_404(ChatRoom.objects.prefetch_related('users'), id=room_id, is_group=True)
    if not room.users.filter(id=request.user.id).exists():
        return request_failed(3, 'not allowed', 403)

    return request_success(data=serialize_group_detail(room, request.user.id))


@csrf_exempt
@jwt_required
def leave_group(request: HttpRequest, room_id: int):
    if request.method != 'DELETE':
        return BAD_METHOD

    room = get_object_or_404(ChatRoom, id=room_id, is_group=True)
    if not room.users.filter(id=request.user.id).exists():
        return request_failed(3, 'not allowed', 403)

    if room.owner_id == request.user.id:
        return request_failed(-3, '群主不能直接退群，请先转让群主', 400)

    room.users.remove(request.user)
    return request_success(data={'room_id': room_id})
