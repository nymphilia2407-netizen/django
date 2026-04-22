import json

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods, require_GET
from django.contrib.auth import get_user_model

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

from .services.friend_service import FriendService
from .models import Friendship


User = get_user_model()


# 🔧 统一响应结构
def success(data=None, info="Succeed", status=200):
    return JsonResponse({
        "code": 0,
        "info": info,
        "data": data
    }, status=status)


def error(info="Error", status=400):
    return JsonResponse({
        "code": 1,
        "info": info,
        "data": None
    }, status=status)


# JWT 认证装饰器
def jwt_required(view_func):
    """
    功能：
    - 从请求头中解析 JWT（JSON Web Token）
    - 验证 token 合法性
    - 将 user 注入 request.user

    请求头格式：
    Authorization: Bearer <token>
    """

    def wrapper(request, *args, **kwargs):
        auth = JWTAuthentication()

        try:
            # authenticate 返回 (user, token) 或 None
            user_auth_tuple = auth.authenticate(request)

            if user_auth_tuple is None:
                return error("Unauthorized", 401)

            request.user, _ = user_auth_tuple

        except InvalidToken:
            return error("Invalid token", 401)

        except Exception:
            return error("Authentication failed", 401)

        return view_func(request, *args, **kwargs)

    return wrapper


# 获取好友列表
@require_GET
@jwt_required
def get_friend_list(request):
    friends = FriendService.get_friends(request.user)

    data = [
        {
            "user_id": u.id,
            "username": u.username
        }
        for u in friends
    ]

    return success(data=data)


# 发送好友请求
@require_http_methods(["POST"])
@jwt_required
def send_friend_request(request):
    try:
        body = json.loads(request.body)
        target_user_id = body.get("target_user_id")

        if not target_user_id:
            return error("缺少 target_user_id", 400)

        try:
            to_user = User.objects.get(id=target_user_id)
        except User.DoesNotExist:
            return error("用户不存在", 404)

        FriendService.send_request(request.user, to_user)

        return success(info="Friend request sent", status=202)

    except json.JSONDecodeError:
        return error("无效 JSON", 400)

    except ValueError as e:
        return error(str(e), 400)


# 获取收到的请求
@require_GET
@jwt_required
def get_received_requests(request):
    requests = FriendService.get_received_requests(request.user)

    data = [
        {
            "request_id": r.id,
            "from_user": {
                "id": r.from_user.id,
                "username": r.from_user.username
            },
            "created_at": r.created_at.isoformat()
        }
        for r in requests
    ]

    return success(data=data)


# 接受好友请求
@require_http_methods(["POST"])
@jwt_required
def accept_friend_request(request, request_id):
    try:
        FriendService.accept_request(request_id, request.user)
        return success(info="Friend accepted")

    except Friendship.DoesNotExist:
        return error("请求不存在", 404)

    except ValueError as e:
        return error(str(e), 400)


# ❌ 拒绝好友请求
@require_http_methods(["POST"])
@jwt_required
def reject_friend_request(request, request_id):
    try:
        FriendService.reject_request(request_id, request.user)
        return success(info="Friend request rejected")

    except ValueError as e:
        return error(str(e), 400)


# 删除好友
@require_http_methods(["DELETE"])
@jwt_required
def delete_friend(request, user_id):
    try:
        try:
            other_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return error("用户不存在", 404)

        FriendService.delete_friend(request.user, other_user)

        return JsonResponse({}, status=204)

    except ValueError as e:
        return error(str(e), 400)