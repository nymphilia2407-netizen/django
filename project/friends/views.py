from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST, require_GET
from django.contrib.auth.models import User
from django.db.models import Q
from .services.friend_service import FriendService
from .models import Friendship


# 1️⃣ 发送好友请求
@require_POST
@login_required
def send_friend_request(request):
    to_user_id = request.POST.get('to_user_id')

    if not to_user_id:
        return JsonResponse({'error': '缺少 to_user_id'}, status=400)

    try:
        to_user = User.objects.get(id=to_user_id)
        FriendService.send_request(request.user, to_user)

        return JsonResponse({'message': '好友请求已发送'})
    except User.DoesNotExist:
        return JsonResponse({'error': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


# 2️⃣ 接受好友请求
@require_POST
@login_required
def accept_friend_request(request):
    request_id = request.POST.get('request_id')

    if not request_id:
        return JsonResponse({'error': '缺少 request_id'}, status=400)

    try:
        FriendService.accept_request(request_id, request.user)
        return JsonResponse({'message': '已添加为好友'})
    except Friendship.DoesNotExist:
        return JsonResponse({'error': '请求不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


# 3️⃣ 拒绝好友请求
@require_POST
@login_required
def reject_friend_request(request):
    request_id = request.POST.get('request_id')

    if not request_id:
        return JsonResponse({'error': '缺少 request_id'}, status=400)

    try:
        friendship = Friendship.objects.get(id=request_id, to_user=request.user)

        if friendship.status != 'pending':
            return JsonResponse({'error': '请求状态错误'}, status=400)

        friendship.status = 'rejected'
        friendship.save()

        return JsonResponse({'message': '已拒绝好友请求'})
    except Friendship.DoesNotExist:
        return JsonResponse({'error': '请求不存在'}, status=404)


# 4️⃣ 获取好友列表
@require_GET
@login_required
def get_friend_list(request):
    friends = FriendService.get_friends(request.user)

    data = []
    for user in friends:
        data.append({
            'id': user.id,
            'username': user.username
        })

    return JsonResponse({'friends': data})


# 5️⃣ 获取收到的好友请求
@require_GET
@login_required
def get_received_requests(request):
    requests = Friendship.objects.filter(
        to_user=request.user,
        status='pending'
    )

    data = []
    for r in requests:
        data.append({
            'id': r.id,
            'from_user': r.from_user.username,
            'from_user_id': r.from_user.id,
            'created_at': r.created_at
        })

    return JsonResponse({'requests': data})


# 6️⃣ 获取发送的好友请求
@require_GET
@login_required
def get_sent_requests(request):
    requests = Friendship.objects.filter(
        from_user=request.user,
        status='pending'
    )

    data = []
    for r in requests:
        data.append({
            'id': r.id,
            'to_user': r.to_user.username,
            'to_user_id': r.to_user.id,
            'created_at': r.created_at
        })

    return JsonResponse({'requests': data})


# 7️⃣ 删除好友（解除关系）
@require_POST
@login_required
def delete_friend(request):
    user_id = request.POST.get('user_id')

    if not user_id:
        return JsonResponse({'error': '缺少 user_id'}, status=400)

    try:
        other_user = User.objects.get(id=user_id)

        friendship = Friendship.objects.filter(
            status='accepted'
        ).filter(
            Q(from_user=request.user, to_user=other_user) |
            Q(from_user=other_user, to_user=request.user)
        ).first()

        if not friendship:
            return JsonResponse({'error': '好友关系不存在'}, status=404)

        friendship.delete()

        return JsonResponse({'message': '已删除好友'})
    except User.DoesNotExist:
        return JsonResponse({'error': '用户不存在'}, status=404)