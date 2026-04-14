from django.shortcuts import render
from django.http import JsonResponse
from .models import ChatRoom, Message

def get_messages(request, room_id):
    user = request.user

    # 找到房间
    room = ChatRoom.objects.get(id=room_id)

    # 权限检查
    if user not in room.users.all():
        return JsonResponse({"error": "Not allowed"}, status=403)

    # 查询消息
    messages = Message.objects.filter(room=room).order_by('timestamp')

    # 转成前端
    data = [
        {
            "sender": m.sender.username,
            "content": m.content,
            "time": m.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        }
        for m in messages
    ]

    return JsonResponse(data, safe=False)