from django.shortcuts import render
from .models import ChatRoom, Message
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import get_user_model

User = get_user_model()

@csrf_exempt
def send_message(request):
    if request.method == 'POST':
        user = request.user
        room_id = request.POST.get('room_id')
        content = request.POST.get('content')

        room = ChatRoom.objects.get(id=room_id)

        # 权限检查
        if user not in room.users.all():
            return HttpResponse("Not allowed")

        Message.objects.create(
            room=room,
            sender=user,
            content=content
        )

        return HttpResponse("Message sent")
    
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