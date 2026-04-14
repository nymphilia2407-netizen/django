from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import get_object_or_404
from .models import ChatRoom, Message

# 发送消息
@csrf_exempt
def send_message(request):
    # 方法校验
    if request.method != 'POST':
        return JsonResponse({"error": "method not allowed"}, status=405)

    # 登录校验
    if not request.user.is_authenticated:
        return JsonResponse({"error": "login required"}, status=401)

    user = request.user
    room_id = request.POST.get('room_id')
    content = request.POST.get('content')

    # 参数校验
    if not room_id or not content:
        return JsonResponse({"error": "missing parameters"}, status=400)

    # 获取房间
    room = get_object_or_404(ChatRoom, id=room_id)

    # 权限校验
    if not room.users.filter(id=user.id).exists():
        return JsonResponse({"error": "not allowed"}, status=403)

    # 创建消息
    message = Message.objects.create(
        room=room,
        sender=user,
        content=content
    )

    return JsonResponse({
        "message": "Message sent",
        "data": {
            "id": message.id,
            "sender": user.username,
            "content": message.content,
            "time": message.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        }
    })

# 获取聊天记录
def get_messages(request, room_id):
    # 方法校验
    if request.method != 'GET':
        return JsonResponse({"error": "method not allowed"}, status=405)

    # 登录校验
    if not request.user.is_authenticated:
        return JsonResponse({"error": "login required"}, status=401)

    user = request.user

    # 获取房间
    room = get_object_or_404(ChatRoom, id=room_id)

    # 权限校验
    if not room.users.filter(id=user.id).exists():
        return JsonResponse({"error": "not allowed"}, status=403)

    # 分页参数（防止数据过大）
    try:
        limit = int(request.GET.get('limit', 20))
        offset = int(request.GET.get('offset', 0))
    except ValueError:
        return JsonResponse({"error": "invalid pagination params"}, status=400)

    # 查询消息（最新在前）
    messages = Message.objects.filter(room=room)\
        .order_by('-timestamp')[offset:offset + limit]

    # 格式化数据
    data = [
        {
            "id": m.id,
            "sender": m.sender.username,
            "content": m.content,
            "time": m.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        }
        for m in messages
    ]

    return JsonResponse({
        "room_id": room.id,
        "count": len(data),
        "messages": data
    })