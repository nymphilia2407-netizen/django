import json
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require
from utils.utils_jwt import check_jwt_token

from django.contrib.auth import get_user_model
from .services.friend_service import FriendService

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
            "avatar": getattr(item["user"], "avatar", str(item["user"].avatar) if hasattr(item["user"], "avatar") else ""),
            "group_name": item["group_name"]
        }
        for item in friends_data
    ]

    return request_success(data=data)


@csrf_exempt
@CheckRequire # This view needs the decorator
@jwt_required
def change_friend_group(req: HttpRequest, friend_id: int):
    if req.method != "PUT":
        return BAD_METHOD
        
    group_name = require(req.json_data, "group_name", "string")
    
    try:
        FriendService.change_group_name(req.user, friend_id, group_name)
        return request_success(info="Succeed")
    except ValueError as e:
        return request_failed(400, str(e))


@csrf_exempt
@CheckRequire # This view needs the decorator
@jwt_required
def send_friend_request(req: HttpRequest):
    if req.method != "POST":
        return BAD_METHOD

    target_user_id = require(req.json_data, "target_user_id", "int")

    try:
        to_user = User.objects.get(id=target_user_id)
    except User.DoesNotExist:
        return request_failed(404, "User not found")

    try:
        FriendService.send_request(req.user, to_user)
        return JsonResponse({"code": 0, "info": "Friend request sent"}, status=202)
    except ValueError as e:
        return request_failed(400, str(e))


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
                "username": r.from_user.username,
                "avatar": getattr(r.from_user, "avatar", "")
            },
            "created_at": r.created_at.isoformat()
        }
        for r in requests
    ]

    return request_success(data=data)


@csrf_exempt
@CheckRequire
@jwt_required
def accept_friend_request(req: HttpRequest, request_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.accept_request(request_id, req.user)
        return request_success(info="Friend accepted")
    except Exception as e:
        return request_failed(400, str(e))


@csrf_exempt
@CheckRequire
@jwt_required
def reject_friend_request(req: HttpRequest, request_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        FriendService.reject_request(request_id, req.user)
        return request_success(info="Friend request rejected")
    except Exception as e:
        return request_failed(400, str(e))


@csrf_exempt
# @CheckRequire # REMOVE decorator from this view
@jwt_required
def delete_friend(req: HttpRequest, friend_id: int):
    if req.method != "DELETE":
        return BAD_METHOD

    try:
        other_user = User.objects.get(id=friend_id)
    except User.DoesNotExist:
        return request_failed(404, "User not found")

    try:
        FriendService.delete_friend(req.user, other_user)
        return HttpResponse(status=204)
    except ValueError as e:
        return request_failed(400, str(e))


@csrf_exempt
@jwt_required
def friend_requests_dispatch(req: HttpRequest):
    """基于请求方法分发处理相同的资源路径 /api/friends/requests"""
    if req.method == "GET":
        return get_received_requests(req)
    elif req.method == "POST":
        return send_friend_request(req)
    return BAD_METHOD
