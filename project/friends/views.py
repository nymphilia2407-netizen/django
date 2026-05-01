import json
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require
from utils.utils_jwt import check_jwt_token

from django.contrib.auth import get_user_model
from .services.friend_service import FriendService

User = get_user_model()


# JWT 认证装饰器
def jwt_required(view_func):
    """
    功能：
    - 从请求头获取 JWT（JSON Web Token）
    - 校验 token
    - 将 user 注入 request.user

    请求头格式：
    Authorization: Bearer <token>
    """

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

        # 注入 user
        req.user = user

        return view_func(req, *args, **kwargs)

    return wrapper


# 获取好友列表
@csrf_exempt
@CheckRequire
@jwt_required
def get_friend_list(req: HttpRequest):

    if req.method != "GET":
        return BAD_METHOD

    friends = FriendService.get_friends(req.user)

    data = [
        {
            "user_id": u.id,
            "username": u.username,
            "avatar": u.avatar or "",
        }
        for u in friends
    ]

    return request_success(data=data)


# 获取我发出的、仍为 pending 的好友请求（用于前端「已发送」状态）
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
            },
            "created_at": r.created_at.isoformat(),
        }
        for r in pending
    ]

    return request_success(data=data)


# 发送好友请求
@csrf_exempt
@CheckRequire
@jwt_required
def send_friend_request(req: HttpRequest):

    if req.method != "POST":
        return BAD_METHOD

    body = json.loads(req.body.decode("utf-8"))

    target_user_id = require(body, "target_user_id", "int")

    try:
        to_user = User.objects.get(id=target_user_id)
    except User.DoesNotExist:
        return request_failed(404, "User not found")

    try:
        FriendService.send_request(req.user, to_user)
        return JsonResponse({"code": 0, "info": "Friend request sent", "data": {}})

    except ValueError as e:
        return request_failed(400, str(e))


# 获取收到的请求
@csrf_exempt
@CheckRequire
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
                "username": r.from_user.username
            },
            "created_at": r.created_at.isoformat()
        }
        for r in requests
    ]

    return request_success(data=data)


# 接受好友请求
@csrf_exempt
@CheckRequire
@jwt_required
def accept_friend_request(req: HttpRequest, request_id: int):

    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.accept_request(request_id, req.user)
        return JsonResponse({"code": 0, "info": "Friend accepted", "data": {}})

    except Exception as e:
        return request_failed(400, str(e))


# 拒绝好友请求
@csrf_exempt
@CheckRequire
@jwt_required
def reject_friend_request(req: HttpRequest, request_id: int):

    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.reject_request(request_id, req.user)
        return JsonResponse({"code": 0, "info": "Friend request rejected", "data": {}})

    except Exception as e:
        return request_failed(400, str(e))


# 删除好友
@csrf_exempt
@CheckRequire
@jwt_required
def delete_friend(req: HttpRequest, user_id: int):

    if req.method != "DELETE":
        return BAD_METHOD

    try:
        other_user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return request_failed(404, "User not found")

    try:
        FriendService.delete_friend(req.user, other_user)
        return JsonResponse({"code": 0, "info": "Friend deleted", "data": {}})

    except ValueError as e:
        return request_failed(400, str(e))