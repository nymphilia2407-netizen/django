import json

from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods, require_GET
from django.contrib.auth.models import User
from .models import Friendship

from .services.friend_service import FriendService


# 统一响应格式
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


# 获取好友列表
# GET /api/friends
@require_GET
@login_required
def get_friend_list(request):
    friends = FriendService.get_friends(request.user)

    data = [
        {
            "user_id": user.id,
            "username": user.username
        }
        for user in friends
    ]

    return success(data=data)


# 发送好友请求
# POST /api/friends/requests
@require_http_methods(["POST"])
@login_required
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
        return error("无效的 JSON 数据", 400)

    except ValueError as e:
        return error(str(e), 400)


# 获取收到的好友请求
# GET /api/friends/requests
@require_GET
@login_required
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


# 同意好友请求
# POST /api/friends/requests/<request_id>/accept
@require_http_methods(["POST"])
@login_required
def accept_friend_request(request, request_id):
    try:
        FriendService.accept_request(request_id, request.user)
        return success(info="Friend accepted")

    except FriendService.DoesNotExist:
        return error("请求不存在", 404)

    except ValueError as e:
        return error(str(e), 400)


# 拒绝好友请求
# POST /api/friends/requests/<request_id>/reject
@require_http_methods(["POST"])
@login_required
def reject_friend_request(request, request_id):
    try:
        FriendService.reject_request(request_id, request.user)
        return success(info="Friend request rejected")

    except ValueError as e:
        return error(str(e), 400)


# 删除好友
# DELETE /api/friends/<user_id>
@require_http_methods(["DELETE"])
@login_required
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