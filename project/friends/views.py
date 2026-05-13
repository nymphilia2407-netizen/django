import json
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Q

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require
from utils.utils_jwt import check_jwt_token

from django.contrib.auth import get_user_model
from .services.friend_service import FriendService
from .models import Friendship

User = get_user_model()


def jwt_required(view_func):
    def wrapper(req: HttpRequest, *args, **kwargs):
        auth_header = req.headers.get("Authorization")
        if not auth_header:
            return request_failed(2, "Authorization header missing", 401)

        payload = check_jwt_token(auth_header)
        if payload is None:
            return request_failed(2, "Invalid or expired JWT", 401)

        try:
            user = User.objects.get(id=payload["user_id"])
        except User.DoesNotExist:
            return request_failed(3, "User not found", 403)

        req.user = user
        return view_func(req, *args, **kwargs)
    return wrapper


# 获取好友列表
@CheckRequire
@jwt_required
def get_friend_list(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD

    friends_data = FriendService.get_friends(req.user)

    data = [
        {
            "user_id": item["user"].id,
            "username": item["user"].username,
            "avatar": (item["user"].avatar or ""),
            "tag": item["tag"]
        }
        for item in friends_data
    ]

    return request_success(data=data)


# 获取我发出的、仍为 pending 的好友请求
@csrf_exempt
@CheckRequire
@jwt_required
def get_sent_requests(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD

    pending = FriendService.get_sent_requests(req.user)

    data = [
        {
            "request_id": r.id,
            "to_user": {
                "user_id": r.to_user.id,
                "username": r.to_user.username,
                "avatar": (r.to_user.avatar or ""),
                "email": r.to_user.email or "",
                "birthday": getattr(r.to_user, "birthday", None) or "",
                "address": getattr(r.to_user, "address", None) or "",
                "signature": getattr(r.to_user, "signature", None) or "",
            },
            "created_at": r.created_at.isoformat(),
        }
        for r in pending
    ]

    return request_success(data=data)


# 修改好友分组（tag）
@csrf_exempt
@CheckRequire
@jwt_required
def change_friend_group(req: HttpRequest, friend_id: int):
    if req.method != "PUT":
        return BAD_METHOD

    tag = require(req.json_data, "tag", "string")

    try:
        FriendService.change_group_name(req.user, friend_id, tag)
        return request_success(info="Succeed")
    except ValueError as e:
        return request_failed(-2, str(e), 400)

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

# 发送好友请求
@csrf_exempt
@CheckRequire
@jwt_required
def send_friend_request(req: HttpRequest):
    if req.method != "POST":
        return BAD_METHOD

    target_user_id = require(req.json_data, "target_user_id", "int")

    try:
        to_user = User.objects.get(id=target_user_id)
    except User.DoesNotExist:
        return request_failed(-2, "User not found", 400)

    try:
        friendship = FriendService.send_request(req.user, to_user)

        # ========== WebSocket 推送通知 ==========
        channel_layer = get_channel_layer()
        # 1. 通知接收方
        group_name_to = f"friend_notifications_{to_user.id}"
        if friendship.status == 'pending':
            notif_type = 'new_request'
            msg = f"{req.user.username} 向你发送了好友请求"
        elif friendship.status == 'accepted':
            notif_type = 'request_accepted'
            msg = f"{req.user.username} 已成为你的好友"
        else:
            notif_type = 'request_updated'
            msg = f"{req.user.username} 更新了好友请求"

        async_to_sync(channel_layer.group_send)(
            group_name_to,
            {
                'type': 'friend_request.notification',
                'data': {
                    'request_id': friendship.id,
                    'from_user_id': req.user.id,
                    'from_user_name': req.user.username,
                    'status': friendship.status,
                    'type': notif_type,
                    'message': msg,
                }
            }
        )

        # 2. 如果状态变为 accepted（例如反向 pending 自动通过），还需要通知发起方
        if friendship.status == 'accepted':
            group_name_from = f"friend_notifications_{req.user.id}"
            async_to_sync(channel_layer.group_send)(
                group_name_from,
                {
                    'type': 'friend_request.notification',
                    'data': {
                        'request_id': friendship.id,
                        'from_user_id': to_user.id,
                        'from_user_name': to_user.username,
                        'status': 'accepted',
                        'type': 'request_accepted',
                        'message': f"{to_user.username} 已接受你的好友请求",
                    }
                }
            )

        return JsonResponse({"code": 0, "info": "Friend request sent"}, status=202)

    except ValueError as e:
        return request_failed(-2, str(e), 400)


# 获取收到的请求
@jwt_required
def get_received_requests(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD

    requests = FriendService.get_received_requests(req.user)

    data = [
        {
            "request_id": r.id,
            "from_user": {
                "user_id": r.from_user.id,
                "username": r.from_user.username,
                "avatar": (r.from_user.avatar or ""),
                "email": r.from_user.email or "",
                "birthday": getattr(r.from_user, "birthday", None) or "",
                "address": getattr(r.from_user, "address", None) or "",
                "signature": getattr(r.from_user, "signature", None) or "",
            },
            "created_at": r.created_at.isoformat(),
        }
        for r in requests
    ]

    return request_success(data=data)


# 接受好友请求
@csrf_exempt
@jwt_required
def accept_friend_request(req: HttpRequest, request_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.accept_request(request_id, req.user)
        return request_success(info="Friend accepted")
    except ValueError as e:
        return request_failed(-2, str(e), 400)


# 拒绝好友请求
@csrf_exempt
@jwt_required
def reject_friend_request(req: HttpRequest, request_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.reject_request(request_id, req.user)
        return request_success(info="Friend request rejected")
    except ValueError as e:
        return request_failed(-2, str(e), 400)


# 删除好友
@csrf_exempt
@jwt_required
def delete_friend(req: HttpRequest, friend_id: int):
    if req.method != "DELETE":
        return BAD_METHOD

    try:
        other_user = User.objects.get(id=friend_id)
    except User.DoesNotExist:
        return request_failed(-2, "User not found", 400)

    try:
        FriendService.delete_friend(req.user, other_user)
        return HttpResponse(status=204)
    except ValueError as e:
        return request_failed(-2, str(e), 400)


# 获取好友信息（包含当前用户对该好友设置的 tag）
@csrf_exempt
@jwt_required
def info_friend(req: HttpRequest, friend_id: int):
    if req.method != "GET":
        return BAD_METHOD

    try:
        user = User.objects.get(id=friend_id)
    except User.DoesNotExist:
        return request_failed(-2, "User not found", 400)

    # 查询当前用户对该好友设置的分组名（tag）
    tag = ""
    friendship = Friendship.objects.filter(
        status='accepted'
    ).filter(
        Q(from_user=req.user, to_user=user) |
        Q(from_user=user, to_user=req.user)
    ).first()
    if friendship:
        if friendship.from_user == req.user:
            tag = friendship.from_user_tag
        else:
            tag = friendship.to_user_tag

    return request_success(data={
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "avatar": user.avatar or "",
        "birthday": user.birthday,
        "address": user.address,
        "signature": user.signature,
        "tag": tag,                     # 修正：返回正确的 tag
    })


@csrf_exempt
@jwt_required
def friend_requests_dispatch(req: HttpRequest):
    if req.method == "GET":
        return get_received_requests(req)
    elif req.method == "POST":
        return send_friend_request(req)
    return BAD_METHOD


@jwt_required
def get_friend_groups(req: HttpRequest):
    """获取当前用户的所有好友分组名称（tag）去重"""
    if req.method != "GET":
        return BAD_METHOD

    friendships = Friendship.objects.filter(
        Q(from_user=req.user) | Q(to_user=req.user),
        status='accepted'
    )

    groups = set()
    for f in friendships:
        if f.from_user_id == req.user.id:
            groups.add(f.from_user_tag)
        else:
            groups.add(f.to_user_tag)

    return request_success(data=sorted(groups))