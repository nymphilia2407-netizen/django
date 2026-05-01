import json

from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt

from utils.utils_jwt import check_jwt_token
from utils.utils_request import BAD_METHOD, request_failed, request_success

from .models import ChatRoom, Message

User = get_user_model()


def jwt_required(view_func):
    def wrapper(request, *args, **kwargs):
        auth_header = request.headers.get("Authorization")

        if not auth_header:
            return request_failed(2, "Authorization header missing", 401)

        payload = check_jwt_token(auth_header)

        if payload is None:
            return request_failed(2, "Invalid or expired JWT", 401)

        try:
            request.user = User.objects.get(id=payload["user_id"])
        except User.DoesNotExist:
            return request_failed(3, "User not found", 403)

        return view_func(request, *args, **kwargs)

    return wrapper


def serialize_room(room: ChatRoom, current_user: User):
    latest_message = room.messages.select_related("sender").order_by("-created_at").first()

    if room.is_group:
        name = room.name or f"群聊 {room.id}"
        avatar = room.avatar
        other_user_id = None
    else:
        other_user = room.users.exclude(id=current_user.id).first()
        name = other_user.username if other_user else room.name or f"会话 {room.id}"
        avatar = (other_user.avatar if other_user and other_user.avatar else room.avatar)
        other_user_id = other_user.id if other_user else None

    return {
        "room_id": room.id,
        "is_group": room.is_group,
        "name": name,
        "avatar": avatar or "",
        "other_user_id": other_user_id,
        "last_message": latest_message.content if latest_message else "",
        "last_time": latest_message.created_at.isoformat() if latest_message else "",
        "unread_count": room.messages.filter(is_read=False).exclude(sender=current_user).count(),
    }


def get_request_body(request):
    if request.content_type and "application/json" in request.content_type:
        try:
            return json.loads(request.body.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return {}

    return request.POST

# 发送消息
@csrf_exempt
@jwt_required
def send_message(request):
    # 方法校验
    if request.method != 'POST':
        return BAD_METHOD

    user = request.user
    payload = get_request_body(request)
    room_id = payload.get('room_id')
    content = payload.get('content')

    # 参数校验
    if not room_id or not content:
        return request_failed(-2, "missing parameters", 400)

    # 获取房间
    room = get_object_or_404(ChatRoom, id=room_id)

    # 权限校验
    if not room.users.filter(id=user.id).exists():
        return request_failed(3, "not allowed", 403)

    # 创建消息
    message = Message.objects.create(
        room=room,
        sender=user,
        content=content
    )

    return request_success(data={
        "id": message.id,
        "room_id": room.id,
        "sender_id": user.id,
        "sender": user.username,
        "content": message.content,
        "created_at": message.created_at.isoformat(),
        "is_read": message.is_read,
    })


@csrf_exempt
@jwt_required
def get_chat_rooms(request):
    if request.method != 'GET':
        return BAD_METHOD

    rooms = request.user.chatrooms.prefetch_related("users", "messages").order_by("-created_at")

    return request_success(data=[serialize_room(room, request.user) for room in rooms])

# 获取聊天记录
@csrf_exempt
@jwt_required
def get_messages(request, room_id):
    # 方法校验
    if request.method != 'GET':
        return BAD_METHOD

    user = request.user

    # 获取房间
    room = get_object_or_404(ChatRoom, id=room_id)

    # 权限校验
    if not room.users.filter(id=user.id).exists():
        return request_failed(3, "not allowed", 403)

    # 分页参数（防止数据过大）
    try:
        limit = int(request.GET.get('limit', 20))
        offset = int(request.GET.get('offset', 0))
    except ValueError:
        return request_failed(-2, "invalid pagination params", 400)

    # 查询消息（最新在前）
    messages = Message.objects.filter(room=room)\
        .select_related("sender")\
        .order_by('-created_at')[offset:offset + limit]

    # 格式化数据
    data = []
    for m in messages:
        sender = m.sender
        data.append({
            "id": m.id,
            "room_id": room.id,
            "sender_id": m.sender_id,
            "sender_username": sender.username if sender else "",
            "sender_avatar": (sender.avatar or "") if sender else "",
            "content": m.content,
            "created_at": m.created_at.isoformat(),
            "is_read": m.is_read,
        })

    return request_success(data={
        "room_id": room.id,
        "count": len(data),
        "messages": data
    })