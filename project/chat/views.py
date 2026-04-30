import json
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Q, Count, Max, Subquery, OuterRef
from django.contrib.auth import get_user_model

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require
from utils.utils_jwt import check_jwt_token

from .models import Conversation, ConversationParticipant, Message, GroupAnnouncement, GroupInvitation
from friends.services.friend_service import FriendService

User = get_user_model()

def jwt_required(view_func):
    def wrapper(req: HttpRequest, *args, **kwargs):
        token = req.headers.get('Authorization', '').split(' ')[-1]
        payload = check_jwt_token(token)
        if not payload:
            return JsonResponse({"code": 2, "info": "Invalid or expired JWT"}, status=401)
        
        try:
            req.user = User.objects.get(id=payload['user_id'])
            return view_func(req, *args, **kwargs)
        except User.DoesNotExist:
            return JsonResponse({"code": 2, "info": "User not found"}, status=401)
    return wrapper

@csrf_exempt
@CheckRequire
@jwt_required
def conversation_list(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD

    # 获取用户参与的所有会话
    user_participations = ConversationParticipant.objects.filter(user=req.user).select_related('conversation')

    # 子查询获取每个会话的最后一条消息
    last_message_subquery = Message.objects.filter(
        conversation=OuterRef('conversation_id')
    ).order_by('-timestamp').values('content', 'timestamp')[:1]

    data = []
    for part in user_participations:
        conv = part.conversation
        last_message_info = conv.messages.order_by('-timestamp').values('content', 'timestamp').first()

        # 计算未读数
        unread_count = 0
        if part.last_read_message_id:
            unread_count = conv.messages.filter(id__gt=part.last_read_message_id).count()
        else:
            unread_count = conv.messages.count()

        conv_data = {
            "conversation_id": conv.id,
            "type": "group" if conv.is_group else "private",
            "is_pinned": part.is_pinned,
            "is_muted": part.is_muted,
            "unread_count": unread_count,
            "last_message": last_message_info
        }

        if conv.is_group:
            conv_data["name"] = conv.name
            conv_data["avatar"] = "" # 可补充群头像逻辑
        else:
            # 私聊，获取对方信息
            other_user = conv.participants.exclude(user=req.user).first().user
            conv_data["name"] = other_user.username
            conv_data["avatar"] = other_user.avatar or ""
        
        data.append(conv_data)

    # 根据置顶和最后消息时间排序
    data.sort(key=lambda x: (not x['is_pinned'], x['last_message']['timestamp'] if x['last_message'] else ''), reverse=True)

    return request_success(data=data)


@csrf_exempt
@CheckRequire
@jwt_required
def conversation_settings(req: HttpRequest, conv_id: int):
    if req.method != "PUT":
        return BAD_METHOD
    
    try:
        participant = ConversationParticipant.objects.get(conversation_id=conv_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(404, "Conversation not found", status_code=404)  

    body = json.loads(req.body.decode("utf-8"))
    is_pinned = body.get("is_pinned")
    is_muted = body.get("is_muted")

    if is_pinned is not None:
        participant.is_pinned = is_pinned
    if is_muted is not None:
        participant.is_muted = is_muted
    
    participant.save()
    return request_success(info="Succeed")


@csrf_exempt
@CheckRequire
@jwt_required
def conversation_messages(req: HttpRequest, conv_id: int):
    try:
        ConversationParticipant.objects.get(conversation_id=conv_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "Permission denied", status_code=403)  

    if req.method == "GET":
        # ---------- 解析查询参数 ----------
        start_time = req.GET.get('start_time')          # ISO时间字符串
        sender_id = req.GET.get('sender_id')            # 可传数字
        page = int(req.GET.get('page', 1))              # 默认第1页
        page_size = int(req.GET.get('page_size', 20))   # 默认每页20条

        # ---------- 构建查询 ----------
        messages_qs = Message.objects.filter(conversation_id=conv_id, is_deleted=False)

        # 时间筛选（假设 start_time 表示获取该时间及之后的消息）
        if start_time:
            messages_qs = messages_qs.filter(timestamp__gte=start_time)

        # 发送者筛选
        if sender_id:
            messages_qs = messages_qs.filter(sender_id=int(sender_id))

        # 预加载回复消息的发送者，避免 N+1 查询
        messages_qs = messages_qs.select_related('reply_to__sender')

        # 按时间倒序（最新的在前）
        messages_qs = messages_qs.order_by('-timestamp')

        # ---------- 分页 ----------
        from django.core.paginator import Paginator, EmptyPage

        paginator = Paginator(messages_qs, page_size)
        try:
            page_obj = paginator.page(page)
        except EmptyPage:
            # 超出页码范围时返回空列表，current_page 保持为请求的页
            page_obj = []
            current_page = page
            total_pages = paginator.num_pages
        else:
            current_page = page_obj.number
            total_pages = paginator.num_pages

        # 根据 page_obj 是否为空来准备消息数据
        if page_obj == []:
            messages_data = []
        else:
            messages_data = [
                {
                    "message_id": msg.id,
                    "sender": {"user_id": msg.sender.id, "username": msg.sender.username} if msg.sender else None,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(),
                    "reply_to": {
                        "message_id": msg.reply_to.id,
                        "sender_username": msg.reply_to.sender.username if msg.reply_to.sender else "Unknown",
                        "content": msg.reply_to.content
                    } if msg.reply_to else None,
                    "reply_count": msg.reply_count
                }
                for msg in page_obj
            ]

        return request_success(data={
            "messages": messages_data,
            "total_pages": total_pages,
            "current_page": current_page
        })

        # ---------- 序列化消息 ----------
        data = [
            {
                "message_id": msg.id,
                "sender": {"user_id": msg.sender.id, "username": msg.sender.username} if msg.sender else None,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat(),
                "reply_to": {
                    "message_id": msg.reply_to.id,
                    "sender_username": msg.reply_to.sender.username if msg.reply_to.sender else "Unknown",
                    "content": msg.reply_to.content
                } if msg.reply_to else None,
                "reply_count": msg.reply_count
            }
            for msg in page_obj
        ]

        return request_success(data={
            "messages": data,
            "total_pages": paginator.num_pages,
            "current_page": page_obj.number
        })
    
    elif req.method == "DELETE":
        # 逻辑删除，实际项目中应添加一个关联表来记录用户删除了哪些消息
        # 此处为简化实现，直接返回成功
        return HttpResponse(status=204)
    
    return BAD_METHOD


@csrf_exempt
@CheckRequire
@jwt_required
def group_manage(req: HttpRequest):
    if req.method != "POST":
        return BAD_METHOD
    
    body = json.loads(req.body.decode("utf-8"))
    group_name = require(body, "group_name", "string")
    member_ids = require(body, "member_ids", "list")

    # 验证成员是否都是好友
    for mid in member_ids:
        try:
            other_user = User.objects.get(id=mid)
            if not FriendService.are_friends(req.user, other_user):
                return request_failed(400, f"User {mid} is not your friend.", status_code=400)  
        except User.DoesNotExist:
            return request_failed(400, f"User {mid} does not exist.", status_code=400)          

    # 创建群聊和参与者
    conv = Conversation.objects.create(is_group=True, name=group_name)
    
    # 添加群主
    ConversationParticipant.objects.create(conversation=conv, user=req.user, role='owner')
    # 添加成员
    for mid in member_ids:
        member_user = User.objects.get(id=mid)
        ConversationParticipant.objects.create(conversation=conv, user=member_user, role='member')

    return JsonResponse({
        "code": 0, "info": "Group created",
        "data": {"conversation_id": conv.id, "group_name": conv.name}
    }, status=201)


@csrf_exempt
@CheckRequire
@jwt_required
def group_detail(req: HttpRequest, group_id: int):
    if req.method != "GET":
        return BAD_METHOD

    try:
        conv = Conversation.objects.get(id=group_id, is_group=True)
        # 验证用户是否是成员
        ConversationParticipant.objects.get(conversation=conv, user=req.user)
    except (Conversation.DoesNotExist, ConversationParticipant.DoesNotExist):
        return request_failed(404, "Group not found or permission denied", status_code=404)  

    members = ConversationParticipant.objects.filter(conversation=conv).select_related('user')
    announcements = GroupAnnouncement.objects.filter(conversation=conv).order_by('-created_at')

    data = {
        "group_name": conv.name,
        "members": [{"user_id": m.user.id, "username": m.user.username, "role": m.role} for m in members],
        "announcements": [
            {
                "author_username": a.author.username if a.author else "Unknown",
                "content": a.content,
                "created_at": a.created_at.isoformat()
            }
            for a in announcements
        ]
    }
    return request_success(data=data)


@csrf_exempt
@CheckRequire
@jwt_required
def group_members(req: HttpRequest, group_id: int):
    # 权限检查
    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)  

    if req.method == "POST": # 邀请
        body = json.loads(req.body.decode("utf-8"))
        user_ids = require(body, "user_ids", "list")
        invitations = []
        for uid in user_ids:
            try:
                invitee = User.objects.get(id=uid)
                # 检查是否已是成员
                if ConversationParticipant.objects.filter(conversation_id=group_id, user=invitee).exists():
                    continue
                # 检查是否已有待处理邀请
                inv, created = GroupInvitation.objects.get_or_create(
                    group_id=group_id,
                    invitee=invitee,
                    defaults={'inviter': req.user, 'status': 'pending'}
                )
                if created:
                    invitations.append(invitee.username)
            except User.DoesNotExist:
                continue
        return request_success(info=f"Invitation sent to: {', '.join(invitations)}")

    if user_part.role not in ['owner', 'admin']:
        return request_failed(3, "Permission denied", status_code=403)  

    body = json.loads(req.body.decode("utf-8"))
    target_user_id = require(body, "user_id", "int")

    if req.method == "DELETE": # 移除
        try:
            part_to_delete = ConversationParticipant.objects.get(conversation_id=group_id, user_id=target_user_id)
            if user_part.role == 'admin' and part_to_delete.role != 'member':
                return request_failed(3, "Admin can only remove members.", status_code=403)  
            part_to_delete.delete()
            return request_success(info="Member removed")
        except ConversationParticipant.DoesNotExist:
            return request_failed(404, "Member not found", status_code=404)  

    if req.method == "PUT": # 权限变更
        if user_part.role != 'owner':
            return request_failed(3, "Only owner can change roles.", status_code=403)  
        
        new_role = require(body, "role", "string")
        if new_role not in ['admin', 'member', 'owner']:
            return request_failed(-2, "Invalid role", status_code=400)  

        try:
            part_to_update = ConversationParticipant.objects.get(conversation_id=group_id, user_id=target_user_id)
            if new_role == 'owner':
                user_part.role = 'member'
                user_part.save()
            part_to_update.role = new_role
            part_to_update.save()
            return request_success(info="Role updated")
        except ConversationParticipant.DoesNotExist:
            return request_failed(404, "Member not found", status_code=404)  

    return BAD_METHOD


@csrf_exempt
@CheckRequire
@jwt_required
def group_quit(req: HttpRequest, group_id: int):
    if req.method != "DELETE":
        return BAD_METHOD
    
    try:
        part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
        # 如果是群主退出，需要先转让群主
        if part.role == 'owner' and ConversationParticipant.objects.filter(conversation_id=group_id).count() > 1:
            return request_failed(400, "Owner must transfer ownership before leaving.", status_code=400)  
        part.delete()
        return HttpResponse(status=204)
    except ConversationParticipant.DoesNotExist:
        return request_failed(404, "You are not in this group.", status_code=404)  


@csrf_exempt
@CheckRequire
@jwt_required
def group_announcements(req: HttpRequest, group_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
        if user_part.role not in ['owner', 'admin']:
            return request_failed(3, "Permission denied", status_code=403)  
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)  

    body = json.loads(req.body.decode("utf-8"))
    content = require(body, "content", "string")

    GroupAnnouncement.objects.create(
        conversation_id=group_id,
        author=req.user,
        content=content
    )
    return JsonResponse({"code": 0, "info": "Announcement published"}, status=201)


# 审核群邀请
@csrf_exempt
@CheckRequire
@jwt_required
def process_invitation(req: HttpRequest, group_id: int, invitation_id: int):
    """审核群邀请（接受/拒绝）"""
    if req.method not in ['PUT', 'PATCH']:
        return BAD_METHOD

    # 检查操作者是否是群管理员/群主
    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)

    if user_part.role not in ('owner', 'admin'):
        return request_failed(3, "Permission denied", status_code=403)

    body = json.loads(req.body.decode("utf-8"))
    action = require(body, "action", "string")  # 'accept' or 'reject'

    try:
        invitation = GroupInvitation.objects.select_for_update().get(
            id=invitation_id,
            group_id=group_id,
            status='pending'
        )
    except GroupInvitation.DoesNotExist:
        return request_failed(404, "Invitation not found or already processed.", status_code=404)

    if action == 'accept':
        invitation.status = 'accepted'
        invitation.save()
        # 将被邀请者加入群
        ConversationParticipant.objects.get_or_create(conversation_id=group_id, user=invitation.invitee, defaults={'role': 'member'})
        return request_success(info="Invitation accepted, user joined group.")
    elif action == 'reject':
        invitation.status = 'rejected'
        invitation.save()
        return request_success(info="Invitation rejected.")
    else:
        return request_failed(-2, "Invalid action, must be 'accept' or 'reject'.", status_code=400)