import json
from datetime import datetime
from django.http import HttpRequest,HttpResponse,JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from django.db.models import Q,Count,Max,Subquery,OuterRef
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from utils.utils_encrypt import decrypt_message
from utils.utils_request import BAD_METHOD,request_failed,request_success
from utils.utils_require import CheckRequire,require
from utils.utils_jwt import check_jwt_token
from utils.jwt_user import get_user_by_id_cached

from .avatar_payload import compact_inline_avatar
from .models import Conversation, ConversationParticipant, Message, GroupAnnouncement, GroupInvitation, MessageDeletion, OfflineMention
from .ws_notify import broadcast_group_sync
from friends.services.friend_service import FriendService

User=get_user_model()


def _conversation_list_sort_key(row: dict):
    """置顶优先；同置顶内按最后消息时间降序。时间戳统一为 float，避免与无消息会话的 '' 比较时 TypeError。"""
    lm=row.get('last_message')
    if not lm:
        ts_val=0.0
    else:
        raw=lm.get('timestamp')
        if isinstance(raw,datetime):
            ts_val=raw.timestamp()
        else:
            ts_val=0.0
    return (not row['is_pinned'],ts_val)


# 与 users 群头像 data URL 上限一致（约 4MB 原图 Base64）
MAX_GROUP_AVATAR_LEN=6 * 1024 * 1024
CLIENT_REQUEST_ID_MAX_LEN=128
GROUP_CREATE_IDEMPOTENCY_TTL=120
MAX_MESSAGES_PAGE_SIZE=50
MAX_SEARCH_PAGE_SIZE=50
# 搜索最多扫描条数，避免超大库上全表解密导致长时间阻塞
MAX_SEARCH_MESSAGES_SCAN=8000


def _want_include_avatars(req: HttpRequest) -> bool:
    """GET include_avatars=0|false 时不内联头像（列表/搜索接口）。"""
    raw=req.GET.get("include_avatars","1")
    return str(raw).strip().lower() not in ("0","false","no")


def _sender_avatar_value(user,include_avatars: bool) -> str:
    if not include_avatars:
        return ""
    return compact_inline_avatar(user)


def jwt_required(view_func):
    def wrapper(req: HttpRequest,*args,**kwargs):
        token=req.headers.get('Authorization','').split(' ')[-1]
        payload=check_jwt_token(token)
        if not payload:
            return JsonResponse({"code": 2,"info": "Invalid or expired JWT"},status=401)
        
        user = get_user_by_id_cached(payload['user_id'])
        if user is None:
            return JsonResponse({"code": 2,"info": "User not found"},status=401)
        req.user = user
        return view_func(req,*args,**kwargs)
    return wrapper

@csrf_exempt
@CheckRequire
@jwt_required
def conversation_list(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD

    participations = list(
        ConversationParticipant.objects.filter(user=req.user).select_related('conversation')
    )
    if not participations:
        return request_success(data=[])

    conv_ids = [p.conversation_id for p in participations]
    part_by_conv = {p.conversation_id: p for p in participations}

    deleted_msg_ids = set(
        MessageDeletion.objects.filter(user=req.user).values_list('message_id', flat=True)
    )

    member_count_map = dict(
        ConversationParticipant.objects.filter(conversation_id__in=conv_ids)
        .values('conversation_id')
        .annotate(c=Count('id'))
        .values_list('conversation_id', 'c')
    )

    private_conv_ids = [p.conversation_id for p in participations if not p.conversation.is_group]
    other_user_map = {}
    if private_conv_ids:
        for cp in (
            ConversationParticipant.objects.filter(conversation_id__in=private_conv_ids)
            .exclude(user=req.user)
            .select_related('user')
        ):
            other_user_map[cp.conversation_id] = cp.user

    friend_ids = FriendService.get_friend_ids(req.user)

    def _message_visible_for_part(msg, part, *, require_active=True):
        conv = part.conversation
        if msg['id'] in deleted_msg_ids:
            return False
        if require_active and msg.get('is_deleted'):
            return False
        if part.deleted_at and msg['timestamp'] <= part.deleted_at:
            return False
        if conv.is_group and part.joined_at and msg['timestamp'] < part.joined_at:
            return False
        return True

    last_message_by_conv = {}
    unread_counts = {cid: 0 for cid in conv_ids}

    candidate_msgs = (
        Message.objects.filter(conversation_id__in=conv_ids)
        .exclude(id__in=deleted_msg_ids)
        .values('id', 'conversation_id', 'content', 'timestamp', 'sender_id', 'is_deleted')
        .order_by('conversation_id', '-timestamp')
        .iterator(chunk_size=500)
    )

    for msg in candidate_msgs:
        conv_id = msg['conversation_id']
        part = part_by_conv[conv_id]

        if conv_id not in last_message_by_conv and _message_visible_for_part(msg, part, require_active=False):
            last_message_by_conv[conv_id] = msg

        if msg['sender_id'] != req.user.id and _message_visible_for_part(msg, part, require_active=True):
            lr = part.last_read_message_id
            if lr is None or msg['id'] > lr:
                unread_counts[conv_id] += 1

    data = []
    for part in participations:
        conv = part.conversation
        conv_id = conv.id

        last_message_info = last_message_by_conv.get(conv_id)
        if last_message_info and last_message_info.get('content'):
            last_message_info = {
                'content': decrypt_message(last_message_info['content']),
                'timestamp': last_message_info['timestamp'],
            }

        conv_data = {
            "conversation_id": conv_id,
            "type": "group" if conv.is_group else "private",
            "is_pinned": part.is_pinned,
            "is_muted": part.is_muted,
            "unread_count": unread_counts.get(conv_id, 0),
            "last_message": last_message_info,
        }

        if conv.is_group:
            conv_data["name"] = conv.name
            conv_data["avatar"] = conv.avatar if hasattr(conv, 'avatar') else ""
            conv_data["member_count"] = member_count_map.get(conv_id, 0)
        else:
            other_user = other_user_map.get(conv_id)
            if other_user is None:
                continue
            if other_user.id not in friend_ids:
                continue
            conv_data["name"] = other_user.username
            conv_data["avatar"] = other_user.avatar or ""
            conv_data["other_user_id"] = other_user.id

        data.append(conv_data)

    data.sort(key=_conversation_list_sort_key, reverse=True)
    return request_success(data=data)


@csrf_exempt
@CheckRequire
@jwt_required
def conversation_settings(req: HttpRequest,conv_id: int):
    if req.method !="PUT":
        return BAD_METHOD
    
    try:
        participant=ConversationParticipant.objects.get(conversation_id=conv_id,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(404,"Conversation not found",status_code=404)  

    body=json.loads(req.body.decode("utf-8"))
    is_pinned=body.get("is_pinned")
    is_muted=body.get("is_muted")

    if is_pinned is not None:
        participant.is_pinned=is_pinned
    if is_muted is not None:
        participant.is_muted=is_muted
    
    participant.save()
    return request_success(info="Succeed")


@csrf_exempt
@CheckRequire
@jwt_required
def conversation_messages(req: HttpRequest,conv_id: int):
    try:
        ConversationParticipant.objects.get(conversation_id=conv_id,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"Permission denied",status_code=403)  

    if req.method=="GET":
        # ---------- 解析查询参数 ----------
        start_time=req.GET.get('start_time')          # ISO时间字符串
        end_time=req.GET.get('end_time')              # ISO时间字符串
        sender_id=req.GET.get('sender_id')            # 可传数字
        page=max(1,int(req.GET.get('page',1)))
        page_size=min(max(1,int(req.GET.get('page_size',20))),MAX_MESSAGES_PAGE_SIZE)

        # ---------- 构建查询 ----------
        messages_qs=Message.objects.filter(conversation_id=conv_id,is_deleted=False)
        
        # 排除当前用户已删除的消息
        deleted_msg_ids = MessageDeletion.objects.filter(user=req.user).values_list('message_id', flat=True)
        messages_qs = messages_qs.exclude(id__in=deleted_msg_ids)

        # 时间筛选（假设 start_time 表示获取该时间及之后的消息）
        if start_time:
            messages_qs=messages_qs.filter(timestamp__gte=start_time)
        if end_time:
            messages_qs=messages_qs.filter(timestamp__lt=end_time)

        # 发送者筛选
        if sender_id:
            messages_qs=messages_qs.filter(sender_id=int(sender_id))

        # 预加载发送者与回复消息的发送者，避免 N+1 查询
        messages_qs=messages_qs.select_related('sender','reply_to__sender')

        # 按时间倒序（最新的在前）
        messages_qs=messages_qs.order_by('-timestamp')

        # 在 GET 分支中，构建 messages_qs 之后，添加：
        try:
            participant = ConversationParticipant.objects.select_related('conversation').get(
                conversation_id=conv_id, user=req.user
            )
            if participant.deleted_at:
                messages_qs = messages_qs.filter(timestamp__gt=participant.deleted_at)
            if participant.conversation.is_group and participant.joined_at:
                messages_qs = messages_qs.filter(timestamp__gte=participant.joined_at)
        except ConversationParticipant.DoesNotExist:
            pass

        # ---------- 分页：默认游标分页（无 COUNT）；legacy page>1 仍走 Paginator ----------
        before_message_id = req.GET.get('before_message_id')
        use_legacy_page = req.GET.get('page') not in (None, '', '1') and not before_message_id

        if not use_legacy_page:
            limit = page_size
            cursor_qs = messages_qs
            if before_message_id:
                try:
                    cursor_qs = cursor_qs.filter(id__lt=int(before_message_id))
                except (TypeError, ValueError):
                    return request_failed(-2, "Invalid before_message_id", status_code=400)

            batch = list(cursor_qs.order_by('-timestamp')[: limit + 1])
            has_more = len(batch) > limit
            if has_more:
                batch = batch[:limit]

            user_avatars = {}
            messages_data = []
            for msg in batch:
                messages_data.append({
                    "message_id": msg.id,
                    "sender": {
                        "user_id": msg.sender.id,
                        "username": msg.sender.username,
                    } if msg.sender else None,
                    "content": decrypt_message(msg.content) if msg.content else "",
                    "timestamp": msg.timestamp.isoformat(),
                    "reply_to": {
                        "message_id": msg.reply_to.id,
                        "sender_username": msg.reply_to.sender.username if msg.reply_to.sender else "Unknown",
                        "content": decrypt_message(msg.reply_to.content) if msg.reply_to.content else ""
                    } if msg.reply_to else None,
                    "reply_count": msg.reply_count
                })

            oldest_message_id = batch[-1].id if batch else None
            return request_success(data={
                "messages": messages_data,
                "user_avatars": user_avatars,
                "has_more": has_more,
                "oldest_message_id": oldest_message_id,
                "total_pages": 1 if not has_more else 2,
                "current_page": 1,
            })

        # ---------- legacy offset 分页（兼容旧客户端） ----------
        from django.core.paginator import Paginator,EmptyPage

        paginator=Paginator(messages_qs,page_size)
        try:
            page_obj=paginator.page(page)
        except EmptyPage:
            # 超出页码范围时返回空列表，current_page 保持为请求的页
            page_obj=[]
            current_page=page
            total_pages=paginator.num_pages
        else:
            current_page=page_obj.number
            total_pages=paginator.num_pages

        # 根据 page_obj 是否为空来准备消息数据
        if page_obj == []:
            messages_data = []
            user_avatars = {}
        else:
            # 头像由群成员/好友接口与 WS 预热，历史列表不再批量附带 user_avatars，避免多用户×4MB 撑爆响应
            user_avatars = {}
            messages_data = []
            for msg in page_obj:
                messages_data.append({
                    "message_id": msg.id,
                    "sender": {
                        "user_id": msg.sender.id,
                        "username": msg.sender.username,
                    } if msg.sender else None,
                    "content": decrypt_message(msg.content) if msg.content else "",   # 解密
                    "timestamp": msg.timestamp.isoformat(),
                    "reply_to": {
                        "message_id": msg.reply_to.id,
                        "sender_username": msg.reply_to.sender.username if msg.reply_to.sender else "Unknown",
                        "content": decrypt_message(msg.reply_to.content) if msg.reply_to.content else ""   # 解密回复内容
                    } if msg.reply_to else None,
                    "reply_count": msg.reply_count
                })

        return request_success(data={
            "messages": messages_data,
            "user_avatars": user_avatars,
            "has_more": current_page < total_pages,
            "oldest_message_id": messages_data[-1]["message_id"] if messages_data else None,
            "total_pages": total_pages,
            "current_page": current_page
        })
    
    elif req.method=="DELETE":
        try:
            participant = ConversationParticipant.objects.get(conversation_id=conv_id, user=req.user)
        except ConversationParticipant.DoesNotExist:
            return request_failed(403, "Permission denied", status_code=403)

        from django.utils import timezone
        participant.deleted_at = timezone.now()
        participant.save(update_fields=['deleted_at'])

        return HttpResponse(status=204)
    
    return BAD_METHOD

@csrf_exempt
@CheckRequire
@jwt_required
def delete_message(req: HttpRequest, conv_id: int, message_id: int):
    """删除单条消息（仅对自己不可见）"""
    if req.method != "DELETE":
        return BAD_METHOD

    # 检查用户是否为会话参与者
    try:
        ConversationParticipant.objects.get(conversation_id=conv_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "Permission denied", status_code=403)

    # 检查消息是否存在且属于该会话
    try:
        message = Message.objects.get(id=message_id, conversation_id=conv_id)
    except Message.DoesNotExist:
        return request_failed(404, "Message not found", status_code=404)

    # 创建删除记录（如果已存在则忽略，幂等）
    MessageDeletion.objects.get_or_create(message=message, user=req.user)

    return HttpResponse(status=204)  # 无内容，表示成功

@csrf_exempt
@CheckRequire
@jwt_required
def group_manage(req: HttpRequest):
    # ---------- 获取群聊列表 ----------
    if req.method == "GET":
        groups = (
            Conversation.objects.filter(is_group=True, participants__user=req.user)
            .annotate(member_count=Count('participants', distinct=True))
            .distinct()
        )

        # 批量取出这些群对应的群主 user_id
        owner_map = {
            cp.conversation_id: cp.user_id
            for cp in ConversationParticipant.objects.filter(
                conversation__in=groups,
                role='owner'
            )
        }

        data = [{
            "conversation_id": g.id,
            "group_name": g.name,
            "avatar": g.avatar or "",
            "owner_id": owner_map.get(g.id),
            "member_count": g.member_count,
            "created_at": g.created_at.isoformat(),
        } for g in groups]

        return request_success(data=data)

    if req.method !="POST":
        return BAD_METHOD

    body=req.json_data
    group_name=require(body,"group_name","string").strip()
    member_ids_raw=require(body,"member_ids","list")

    if not group_name:
        return request_failed(400,"group_name cannot be empty",status_code=400)

    try:
        member_ids=list(dict.fromkeys(int(mid) for mid in member_ids_raw))
    except (ValueError,TypeError):
        return request_failed(400,"member_ids must be a list of integers",status_code=400)

    if len(member_ids)==0:
        return request_failed(400,"member_ids must contain at least one friend",status_code=400)

    client_request_id=body.get("client_request_id")
    cache_key=None
    if client_request_id is not None:
        if not isinstance(client_request_id,str):
            return request_failed(400,"client_request_id must be a string",status_code=400)
        client_request_id=client_request_id.strip()
        if len(client_request_id) > CLIENT_REQUEST_ID_MAX_LEN:
            return request_failed(400,"client_request_id too long",status_code=400)
        if client_request_id:
            cache_key=f"grp_create:{req.user.id}:{client_request_id}"
            cached_conv_id=cache.get(cache_key)
            if cached_conv_id is not None:
                try:
                    conv_existing=Conversation.objects.get(id=int(cached_conv_id),is_group=True)
                    ConversationParticipant.objects.get(conversation=conv_existing,user=req.user)
                except (Conversation.DoesNotExist,ConversationParticipant.DoesNotExist,ValueError,TypeError):
                    cache.delete(cache_key)
                else:
                    return JsonResponse(
                        {
                            "code": 0,
                            "info": "Group created",
                            "data": {
                                "conversation_id": conv_existing.id,
                                "group_name": conv_existing.name or "",
                                "avatar": getattr(conv_existing,"avatar","") or "",
                            },
                        },
                        status=201,
                    )

    for mid in member_ids:
        try:
            other_user=User.objects.get(id=mid)
            if not FriendService.are_friends(req.user,other_user):
                return request_failed(400,f"User {mid} is not your friend.",status_code=400)
        except User.DoesNotExist:
            return request_failed(400,f"User {mid} does not exist.",status_code=400)

    with transaction.atomic():
        conv=Conversation.objects.create(is_group=True,name=group_name,avatar="")
        ConversationParticipant.objects.create(conversation=conv,user=req.user,role="owner")
        for mid in member_ids:
            member_user=User.objects.get(id=mid)
            ConversationParticipant.objects.create(conversation=conv,user=member_user,role="member")

    if cache_key:
        cache.set(cache_key,conv.id,GROUP_CREATE_IDEMPOTENCY_TTL)

    sync_user_ids=list(dict.fromkeys([req.user.id,*member_ids]))
    broadcast_group_sync(
        sync_user_ids,
        {
            "action": "created",
            "conversation_id": conv.id,
            "group_name": conv.name or "",
            "avatar": "",
            "creator_username": req.user.username,
        },
    )

    return JsonResponse(
        {
            "code": 0,
            "info": "Group created",
            "data": {
                "conversation_id": conv.id,
                "group_name": conv.name or "",
                "avatar": "",
            },
        },
        status=201,
    )


@csrf_exempt
@CheckRequire
@jwt_required
def group_avatar(req: HttpRequest,group_id: int):
    """群主单独上传群头像（与建群请求分离以降低创建延时）。"""
    if req.method !="PUT":
        return BAD_METHOD

    try:
        conv=Conversation.objects.get(id=group_id,is_group=True)
    except Conversation.DoesNotExist:
        return request_failed(404,"Group not found",status_code=404)

    try:
        part=ConversationParticipant.objects.get(conversation=conv,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"not allowed",status_code=403)

    if part.role !="owner":
        return request_failed(403,"只有群主可以设置群头像",status_code=403)

    body=req.json_data
    avatar_raw=body.get("avatar")
    if not isinstance(avatar_raw,str) or not avatar_raw.strip():
        return request_failed(400,"avatar is required",status_code=400)
    if len(avatar_raw) > MAX_GROUP_AVATAR_LEN:
        return request_failed(400,"Avatar data too large",status_code=400)

    conv.avatar=avatar_raw
    conv.save(update_fields=["avatar"])

    member_ids=list(
        ConversationParticipant.objects.filter(conversation=conv).values_list("user_id",flat=True)
    )
    broadcast_group_sync(
        member_ids,
        {
            "action": "avatar_updated",
            "conversation_id": conv.id,
            "group_name": conv.name or "",
            "avatar": conv.avatar or "",
        },
    )

    return JsonResponse(
        {
            "code": 0,
            "info": "Succeed",
            "data": {"conversation_id": conv.id,"avatar": conv.avatar or ""},
        },
        status=200,
    )


@csrf_exempt
@CheckRequire
@jwt_required
def group_detail(req: HttpRequest,group_id: int):
    # ---------- 解散群聊 ----------
    if req.method=="DELETE":
        try:
            conv=Conversation.objects.get(id=group_id,is_group=True)
        except Conversation.DoesNotExist:
            return request_failed(404,"Group not found",status_code=404)

        try:
            user_part=ConversationParticipant.objects.get(conversation=conv,user=req.user)
        except ConversationParticipant.DoesNotExist:
            return request_failed(403,"You are not in this group.",status_code=403)

        if user_part.role !="owner":
            return request_failed(3,"Only owner can dissolve the group.",status_code=403)

        # 在删除前取出所有成员 ID，用于广播通知
        member_ids=list(
            ConversationParticipant.objects.filter(conversation=conv)
            .values_list("user_id",flat=True)
        )

        with transaction.atomic():
            conv.delete()  # CASCADE 会自动删除参与者、公告、邀请、消息等

        broadcast_group_sync(
            member_ids,
            {
                "action":"group_dissolved",
                "conversation_id":group_id,
            },
        )
        return JsonResponse({"code":0,"info":"Group dissolved"},status=200)

    # ---------- 修改群名称 ----------
    if req.method=="PATCH":
        try:
            conv=Conversation.objects.get(id=group_id,is_group=True)
        except Conversation.DoesNotExist:
            return request_failed(404,"Group not found",status_code=404)

        try:
            user_part=ConversationParticipant.objects.get(conversation=conv,user=req.user)
        except ConversationParticipant.DoesNotExist:
            return request_failed(403,"You are not in this group.",status_code=403)

        if user_part.role not in ('owner','admin'):
            return request_failed(3,"Permission denied",status_code=403)

        body=req.json_data
        new_name=body.get("group_name","").strip()
        if not new_name:
            return request_failed(-2,"group_name cannot be empty",status_code=400)

        conv.name=new_name
        conv.save(update_fields=['name'])

        # 可选：广播群名称变更
        member_ids=list(
            ConversationParticipant.objects.filter(conversation=conv)
            .values_list("user_id",flat=True)
        )
        broadcast_group_sync(
            member_ids,
            {
                "action":"group_name_updated",
                "conversation_id":conv.id,
                "group_name":conv.name,
            },
        )
        return request_success(info="Group name updated")

    # ---------- 群详情 ----------
    if req.method !="GET":
        return BAD_METHOD

    try:
        conv=Conversation.objects.get(id=group_id,is_group=True)
        user_part=ConversationParticipant.objects.get(conversation=conv,user=req.user)
    except (Conversation.DoesNotExist,ConversationParticipant.DoesNotExist):
        return request_failed(404,"Group not found or permission denied",status_code=404)

    members=ConversationParticipant.objects.filter(conversation=conv).select_related('user')
    announcements=GroupAnnouncement.objects.filter(conversation=conv).select_related('author').order_by('-created_at')
    latest_announcement=announcements.first()

    from django.utils import timezone
    data={
        "group_name": conv.name,
        "avatar": getattr(conv,"avatar","") or "",
        "members": [
            {
                "user_id": m.user.id,
                "username": m.user.username,
                "avatar": compact_inline_avatar(m.user),
                "role": m.role,
                "muted_until": m.muted_until.isoformat() if m.muted_until else None,
                "is_muted": (m.muted_until is not None and m.muted_until > timezone.now())
            }
            for m in members
        ],
        "announcements": [
            {
                "id": a.id,
                "author_id": a.author_id,
                "author_username": a.author.username if a.author else "Unknown",
                "content": a.content,
                "created_at": a.created_at.isoformat(),
                "updated_at": a.updated_at.isoformat(),
            }
            for a in announcements
        ],
        "pending_announcement": _serialize_pending_announcement(
            _resolve_pending_announcement(latest_announcement, user_part)
        ),
    }
    return request_success(data=data)


@csrf_exempt
@CheckRequire
@jwt_required
def group_members(req: HttpRequest,group_id: int):
    # 权限检查
    try:
        user_part=ConversationParticipant.objects.get(conversation_id=group_id,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"You are not in this group.",status_code=403)  

    if req.method=="POST": # 邀请
        body=json.loads(req.body.decode("utf-8"))
        user_ids=require(body,"user_ids","list")
        if user_part.role in ['owner','admin']:                     # 群主/管理员直邀入群
            latest_msg = Message.objects.filter(conversation_id=group_id).order_by('-id').first()
            read_msg_id = latest_msg.id if latest_msg else 0
            joined=[]
            joined_ids=[]
            for uid in user_ids:
                try:
                    invitee=User.objects.get(id=uid)
                except User.DoesNotExist:
                    continue
                if ConversationParticipant.objects.filter(conversation_id=group_id,user=invitee).exists():
                    continue
                GroupInvitation.objects.filter(group_id=group_id,invitee=invitee,status='pending').update(status='accepted')
                ConversationParticipant.objects.get_or_create(conversation_id=group_id,user=invitee,defaults={'role':'member','last_read_message_id': read_msg_id})
                joined.append(invitee.username)
                joined_ids.append(invitee.id)
            if joined:
                conv = Conversation.objects.get(id=group_id)
                member_ids = list(
                    ConversationParticipant.objects.filter(conversation_id=group_id)
                    .values_list('user_id', flat=True)
                )
                broadcast_group_sync(member_ids, {
                    "action": "member_joined",
                    "conversation_id": group_id,
                    "group_name": conv.name or '',
                    "joined_usernames": joined,
                    "joined_user_ids": joined_ids,
                    "operator_username": req.user.username,
                })
                return request_success(info=f"Users joined: {','.join(joined)}")
            else:
                return request_success(info="No new users to add")
        else:                                                       # 普通成员发起待审核邀请
            invitation_ids=[]
            for uid in user_ids:
                try:
                    invitee=User.objects.get(id=uid)
                except User.DoesNotExist:
                    continue
                if ConversationParticipant.objects.filter(conversation_id=group_id,user=invitee).exists():
                    continue
                inv,created=GroupInvitation.objects.get_or_create(
                    group_id=group_id,
                    invitee=invitee,
                    defaults={'inviter': req.user,'status': 'pending'}
                )
                if created:
                    invitation_ids.append(inv.id)
                elif inv.status in ('rejected', 'accepted'):
                    inv.status = 'pending'
                    inv.inviter = req.user
                    inv.save()
                    invitation_ids.append(inv.id)
            if invitation_ids:
                admin_ids = list(
                    ConversationParticipant.objects.filter(
                        conversation_id=group_id, role__in=['owner', 'admin']
                    ).values_list('user_id', flat=True)
                )
                invitee_ids = [
                    inv.invitee_id for inv in GroupInvitation.objects.filter(id__in=invitation_ids)
                ]
                all_target_ids = list(dict.fromkeys(admin_ids + invitee_ids))
                conv = Conversation.objects.get(id=group_id)
                broadcast_group_sync(all_target_ids, {
                    "action": "invitation_pending",
                    "conversation_id": group_id,
                    "group_name": conv.name or '',
                    "inviter_username": req.user.username,
                    "invitee_user_ids": invitee_ids,
                })
                return JsonResponse(
                    {"code":0,"info":"Invitations pending review","data":{"invitation_ids":invitation_ids}}
                )
            else:
                return request_success(info="No new invitations to create")

    if user_part.role not in ['owner','admin']:
        return request_failed(3,"Permission denied",status_code=403)  

    body=json.loads(req.body.decode("utf-8"))
    target_user_id=require(body,"user_id","int")

    if req.method=="DELETE": # 移除
        try:
            part_to_delete=ConversationParticipant.objects.get(conversation_id=group_id,user_id=target_user_id)
            if user_part.role=='admin' and part_to_delete.role !='member':
                return request_failed(3,"Admin can only remove members.",status_code=403)  
            part_to_delete.delete()
            return request_success(info="Member removed")
        except ConversationParticipant.DoesNotExist:
            return request_failed(404,"Member not found",status_code=404)  

    if req.method=="PUT": # 权限变更
        if user_part.role !='owner':
            return request_failed(3,"Only owner can change roles.",status_code=403)  
        
        new_role=require(body,"role","string")
        if new_role not in ['admin','member','owner']:
            return request_failed(-2,"Invalid role",status_code=400)  

        try:
            part_to_update=ConversationParticipant.objects.get(conversation_id=group_id,user_id=target_user_id)
            if new_role=='owner':
                user_part.role='admin'
                user_part.save()
            part_to_update.role=new_role
            part_to_update.save()
            return request_success(info="Role updated")
        except ConversationParticipant.DoesNotExist:
            return request_failed(404,"Member not found",status_code=404)  

    return BAD_METHOD


@csrf_exempt
@CheckRequire
@jwt_required
def group_quit(req: HttpRequest,group_id: int):
    if req.method !="DELETE":
        return BAD_METHOD
    
    try:
        part=ConversationParticipant.objects.get(conversation_id=group_id,user=req.user)
        # 如果是群主退出，需要先转让群主
        if part.role=='owner' and ConversationParticipant.objects.filter(conversation_id=group_id).count() > 1:
            return request_failed(400,"Owner must transfer ownership before leaving.",status_code=400)  
        part.delete()
        return request_success(info="Left group")
    except ConversationParticipant.DoesNotExist:
        return request_failed(404,"You are not in this group.",status_code=404)  


@csrf_exempt
@CheckRequire
@jwt_required
def group_announcements(req: HttpRequest,group_id: int):
    if req.method !="POST":
        return BAD_METHOD

    try:
        user_part=ConversationParticipant.objects.get(conversation_id=group_id,user=req.user)
        if user_part.role not in ['owner','admin']:
            return request_failed(3,"Permission denied",status_code=403)  
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"You are not in this group.",status_code=403)  

    body=json.loads(req.body.decode("utf-8"))
    content=require(body,"content","string")

    announcement = GroupAnnouncement.objects.create(
        conversation_id=group_id,
        author=req.user,
        content=content
    )
    _mark_announcement_acknowledged(user_part, announcement)
    _broadcast_announcement_sync(
        group_id,
        "announcement_published",
        author_username=req.user.username,
        author_user_id=req.user.id,
        operator_user_id=req.user.id,
        announcement_id=announcement.id,
        content=content,
        created_at=announcement.created_at.isoformat(),
    )
    return JsonResponse({"code": 0,"info": "Announcement published"},status=201)

@csrf_exempt
@CheckRequire
@jwt_required
def group_announcement_detail(req: HttpRequest, group_id: int, announcement_id: int):
    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
        if user_part.role not in ['owner', 'admin']:
            return request_failed(3, "Permission denied", status_code=403)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)

    try:
        announcement = GroupAnnouncement.objects.get(id=announcement_id, conversation_id=group_id)
    except GroupAnnouncement.DoesNotExist:
        return request_failed(404, "Announcement not found", status_code=404)

    if req.method == 'PUT':
        body = json.loads(req.body.decode("utf-8"))
        content = require(body, "content", "string")
        announcement.content = content
        announcement.save()
        _mark_announcement_acknowledged(user_part, announcement)
        _broadcast_announcement_sync(
            group_id,
            "announcement_updated",
            author_username=req.user.username,
            author_user_id=announcement.author_id,
            operator_user_id=req.user.id,
            announcement_id=announcement.id,
            content=content,
            updated_at=announcement.updated_at.isoformat(),
        )
        return request_success(info="Announcement updated")

    if req.method == 'DELETE':
        announcement_id = announcement.id
        announcement.delete()
        _broadcast_announcement_sync(
            group_id,
            "announcement_deleted",
            author_username=req.user.username,
            announcement_id=announcement_id,
        )
        return request_success(info="Announcement deleted")

    return BAD_METHOD


@csrf_exempt
@CheckRequire
@jwt_required
def group_pending_announcement(req: HttpRequest, group_id: int):
    if req.method != "GET":
        return BAD_METHOD

    try:
        conv = Conversation.objects.get(id=group_id, is_group=True)
        user_part = ConversationParticipant.objects.get(conversation=conv, user=req.user)
    except (Conversation.DoesNotExist, ConversationParticipant.DoesNotExist):
        return request_failed(404, "Group not found or permission denied", status_code=404)

    latest = (
        GroupAnnouncement.objects.filter(conversation=conv)
        .select_related('author')
        .order_by('-created_at', '-id')
        .first()
    )
    pending = _resolve_pending_announcement(latest, user_part)
    return request_success(data={"pending_announcement": _serialize_pending_announcement(pending)})


@csrf_exempt
@CheckRequire
@jwt_required
def acknowledge_announcement(req: HttpRequest, group_id: int, announcement_id: int):
    if req.method != "POST":
        return BAD_METHOD

    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
        announcement = GroupAnnouncement.objects.get(id=announcement_id, conversation_id=group_id)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)
    except GroupAnnouncement.DoesNotExist:
        return request_failed(404, "Announcement not found", status_code=404)

    _mark_announcement_acknowledged(user_part, announcement)
    return request_success(info="Announcement acknowledged")


# 审核群邀请
@csrf_exempt
@CheckRequire
@jwt_required
def process_invitation(req: HttpRequest,group_id: int,invitation_id: int):
    """审核群邀请（接受/拒绝）"""
    if req.method not in ['PUT','PATCH']:
        return BAD_METHOD

    # 检查操作者是否是群管理员/群主
    try:
        user_part=ConversationParticipant.objects.get(conversation_id=group_id,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"You are not in this group.",status_code=403)

    if user_part.role not in ('owner','admin'):
        return request_failed(3,"Permission denied",status_code=403)

    body=json.loads(req.body.decode("utf-8"))
    action=require(body,"action","string")  # 'accept' or 'reject'

    try:
        invitation=GroupInvitation.objects.select_for_update().get(
            id=invitation_id,
            group_id=group_id,
            status='pending'
        )
    except GroupInvitation.DoesNotExist:
        return request_failed(404,"Invitation not found or already processed.",status_code=404)

    if action=='accept':
        invitation.status='accepted'
        invitation.save()
        latest_msg = Message.objects.filter(conversation_id=group_id).order_by('-id').first()
        read_msg_id = latest_msg.id if latest_msg else 0
        ConversationParticipant.objects.get_or_create(
            conversation_id=group_id,
            user=invitation.invitee,
            defaults={'role': 'member', 'last_read_message_id': read_msg_id},
        )
        member_ids = list(
            ConversationParticipant.objects.filter(conversation_id=group_id)
            .values_list('user_id', flat=True)
        )
        conv = Conversation.objects.get(id=group_id)
        broadcast_group_sync(member_ids, {
            "action": "member_joined",
            "conversation_id": group_id,
            "group_name": conv.name or '',
            "joined_usernames": [invitation.invitee.username],
            "joined_user_ids": [invitation.invitee.id],
            "operator_username": req.user.username,
        })
        return request_success(info="Invitation accepted,user joined group.")
    elif action=='reject':
        invitation.status='rejected'
        invitation.save()
        return request_success(info="Invitation rejected.")
    else:
        return request_failed(-2,"Invalid action,must be 'accept' or 'reject'.",status_code=400)

# 查看群邀请列表（管理员用）
@csrf_exempt
@CheckRequire
@jwt_required
def group_invitations(req: HttpRequest, group_id: int):
    if req.method != "GET":
        return BAD_METHOD

    # 权限：成员且为 owner 或 admin
    try:
        user_part = ConversationParticipant.objects.get(conversation_id=group_id, user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403, "You are not in this group.", status_code=403)

    if user_part.role not in ('owner', 'admin'):
        return request_failed(3, "Permission denied", status_code=403)

    # 支持 ?status=pending (默认) / accepted / rejected
    status_filter = req.GET.get('status', 'pending')
    invitations = GroupInvitation.objects.filter(
        group_id=group_id,
        status=status_filter
    ).select_related('inviter', 'invitee').order_by('-created_at')

    data = [
        {
            "invitation_id": inv.id,
            "inviter": {
                "user_id": inv.inviter.id,
                "username": inv.inviter.username,
                "avatar": getattr(inv.inviter, "avatar", "") or "",
            },
            "invitee": {
                "user_id": inv.invitee.id,
                "username": inv.invitee.username,
                "avatar": getattr(inv.invitee, "avatar", "") or "",
            },
            "status": inv.status,
            "created_at": inv.created_at.isoformat(),
        }
        for inv in invitations
    ]
    return request_success(data=data)

# 成员禁言与解禁
@csrf_exempt
@CheckRequire
@jwt_required
def group_mute_member(req: HttpRequest,group_id: int,user_id: int):
    """
    禁言 / 解除禁言成员
    PATCH /api/groups/<id>/members/<user_id>/mute/
    """
    if req.method !="PATCH":
        return BAD_METHOD

    # 群存在性检查
    try:
        conv=Conversation.objects.get(id=group_id,is_group=True)
    except Conversation.DoesNotExist:
        return request_failed(404,"Group not found",status_code=404)

    # 操作者身份
    try:
        operator=ConversationParticipant.objects.get(conversation=conv,user=req.user)
    except ConversationParticipant.DoesNotExist:
        return request_failed(403,"You are not in this group.",status_code=403)

    # 目标成员身份
    try:
        target=ConversationParticipant.objects.get(conversation=conv,user_id=user_id)
    except ConversationParticipant.DoesNotExist:
        return request_failed(404,"Member not found",status_code=404)

    # 权限：仅群主/管理员可操作
    if operator.role not in ['owner','admin']:
        return request_failed(3,"Permission denied",status_code=403)

    # admin 只能禁言 member，不可禁言 admin/owner
    if operator.role=='admin' and target.role !='member':
        return request_failed(3,"Admin can only mute members.",status_code=403)

    # 不可禁言自己（业务规则，可调整）
    if target.user_id==req.user.id:
        return request_failed(400,"Cannot mute yourself.",status_code=400)

    body=req.json_data
    muted_until=body.get("muted_until")  # ISO 字符串 or None

    # 解除禁言
    if muted_until is None:
        target.muted_until=None
        target.save(update_fields=["muted_until"])
        _broadcast_mute_update(conv.id,user_id,target.muted_until,conv.name or '')
        return request_success(info="Unmuted successfully")

    # 设置禁言前：检查是否已有进行中的禁言
    if target.muted_until and target.muted_until > timezone.now():
        remaining = int((target.muted_until - timezone.now()).total_seconds() / 60)
        return request_failed(400, f"该用户已经有正在进行中的禁言（剩余约{remaining}分钟）", status_code=400)

    # 设置禁言：解析时间
    try:
        dt=parse_datetime(muted_until)
        if dt is None:
            raise ValueError
    except Exception:
        return request_failed(400,"Invalid datetime format",status_code=400)

    # 禁言截止时间必须在未来
    if dt <=timezone.now():
        return request_failed(400,"muted_until must be in the future",status_code=400)

    target.muted_until=dt
    target.save(update_fields=["muted_until"])
    _broadcast_mute_update(conv.id,user_id,target.muted_until,conv.name or '')

    return request_success(info="Muted successfully")

def _resolve_pending_announcement(latest, participant):
    if not latest:
        return None
    # 公告发布者无需确认
    if latest.author_id == participant.user_id:
        return None
    ack_id = participant.last_acknowledged_announcement_id
    ack_at = participant.announcement_acknowledged_at
    if ack_id != latest.id:
        return latest
    if ack_at is None:
        return latest
    if latest.updated_at > ack_at:
        return latest
    return None


def _serialize_pending_announcement(announcement):
    if not announcement:
        return None
    return {
        "id": announcement.id,
        "author_id": announcement.author_id,
        "content": announcement.content,
        "author_username": announcement.author.username if announcement.author else "Unknown",
        "created_at": announcement.created_at.isoformat(),
        "updated_at": announcement.updated_at.isoformat(),
    }


def _mark_announcement_acknowledged(participant, announcement):
    participant.last_acknowledged_announcement_id = announcement.id
    participant.announcement_acknowledged_at = timezone.now()
    participant.save(update_fields=['last_acknowledged_announcement_id', 'announcement_acknowledged_at'])


def _broadcast_announcement_sync(conv_id: int, action: str, **extra) -> None:
    """向群内所有成员广播群公告变更"""
    member_ids = list(
        ConversationParticipant.objects.filter(conversation_id=conv_id)
        .values_list("user_id", flat=True)
    )
    group_name = ""
    try:
        conv = Conversation.objects.only("name").get(id=conv_id)
        group_name = conv.name or ""
    except Conversation.DoesNotExist:
        pass
    broadcast_group_sync(
        member_ids,
        {
            "action": action,
            "conversation_id": conv_id,
            "group_name": group_name,
            **extra,
        },
    )


def _broadcast_mute_update(conv_id: int,user_id: int,muted_until,group_name: str = ''):
    """向群内所有成员广播禁言状态变更"""
    member_ids=list(
        ConversationParticipant.objects.filter(conversation_id=conv_id)
        .values_list("user_id",flat=True)
    )
    broadcast_group_sync(
        member_ids,
        {
            "action": "mute_updated",
            "conversation_id": conv_id,
            "group_name": group_name,
            "user_id": user_id,
            "muted_until": muted_until.isoformat() if muted_until else None,
        },
    )

@csrf_exempt
@jwt_required
def get_unread_mentions(req: HttpRequest):
    if req.method != "GET":
        return BAD_METHOD
    mentions = OfflineMention.objects.filter(user=req.user, is_read=False).select_related('message__sender')
    data = []
    for m in mentions:
        data.append({
            "mention_id": m.id,
            "message_id": m.message.id,
            "conversation_id": m.message.conversation_id,
            "from_user_id": m.message.sender_id,
            "from_username": m.message.sender.username,
            "content_preview": decrypt_message(m.message.content)[:50],
            "created_at": m.created_at.isoformat(),
        })
    return request_success(data=data)

# 标记为已读
@csrf_exempt
@jwt_required
def mark_mention_read(req: HttpRequest, mention_id: int):
    if req.method != "POST":
        return BAD_METHOD
    try:
        mention = OfflineMention.objects.get(id=mention_id, user=req.user)
        mention.is_read = True
        mention.save()
        return request_success()
    except OfflineMention.DoesNotExist:
        return request_failed(404, "Mention not found")

@csrf_exempt
@CheckRequire
@jwt_required
def my_invitations(req: HttpRequest):
    if req.method != 'GET':
        return BAD_METHOD

    invitations = (
        GroupInvitation.objects.filter(
            invitee=req.user,
            status='pending'
        )
        .select_related('inviter', 'group')
        .annotate(member_count=Count('group__participants', distinct=True))
        .order_by('-created_at')
    )

    data = [
        {
            "invitation_id": inv.id,
            "group": {
                "group_id": inv.group.id,
                "group_name": inv.group.name or '',
                "member_count": inv.member_count,
            },
            "inviter": {
                "user_id": inv.inviter.id,
                "username": inv.inviter.username,
                "avatar": getattr(inv.inviter, "avatar", "") or "",
            },
            "created_at": inv.created_at.isoformat(),
        }
        for inv in invitations
    ]
    return request_success(data=data)

@csrf_exempt
@CheckRequire
@jwt_required
def respond_to_invitation(req: HttpRequest, invitation_id: int):
    if req.method not in ['PUT', 'PATCH']:
        return BAD_METHOD

    try:
        invitation = GroupInvitation.objects.select_for_update().get(
            id=invitation_id,
            invitee=req.user,
            status='pending'
        )
    except GroupInvitation.DoesNotExist:
        return request_failed(404, "Invitation not found or already processed.", status_code=404)

    body = json.loads(req.body.decode("utf-8"))
    action = require(body, "action", "string")

    if action == 'accept':
        invitation.status = 'accepted'
        invitation.save()
        latest_msg = Message.objects.filter(conversation=invitation.group).order_by('-id').first()
        read_msg_id = latest_msg.id if latest_msg else 0
        ConversationParticipant.objects.get_or_create(
            conversation=invitation.group,
            user=req.user,
            defaults={'role': 'member', 'last_read_message_id': read_msg_id}
        )
        member_ids = list(
            ConversationParticipant.objects.filter(conversation=invitation.group)
            .values_list('user_id', flat=True)
        )
        broadcast_group_sync(member_ids, {
            "action": "member_joined",
            "conversation_id": invitation.group.id,
            "group_name": invitation.group.name or '',
            "joined_usernames": [req.user.username],
            "joined_user_ids": [req.user.id],
            "operator_username": req.user.username,
        })
        return request_success(info="Invitation accepted, you have joined the group.")
    elif action == 'reject':
        invitation.status = 'rejected'
        invitation.save()
        return request_success(info="Invitation rejected.")
    else:
        return request_failed(-2, "Invalid action, must be 'accept' or 'reject'.", status_code=400)

@csrf_exempt
@CheckRequire
@jwt_required
def search_messages(req: HttpRequest):
    if req.method != 'GET':
        return BAD_METHOD

    keyword = req.GET.get('q', '').strip()
    if not keyword:
        return request_failed(-2, "Missing search keyword", status_code=400)

    page = max(1, int(req.GET.get('page', 1)))
    page_size = min(max(1, int(req.GET.get('page_size', 20))), MAX_SEARCH_PAGE_SIZE)
    # 搜索永不内联头像；count_total=0 时凑满一页即停止扫描（聊天窗快速搜索）
    count_total = str(req.GET.get('count_total', '1')).strip().lower() not in ('0', 'false', 'no')

    participant_convs = list(ConversationParticipant.objects.filter(user=req.user).select_related('conversation'))

    private_conv_ids = [p.conversation_id for p in participant_convs if not p.conversation.is_group]
    other_user_map = {}
    if private_conv_ids:
        for cp in (
            ConversationParticipant.objects.filter(conversation_id__in=private_conv_ids)
            .exclude(user=req.user)
            .select_related('user')
        ):
            other_user_map[cp.conversation_id] = cp.user

    conv_info = {}
    conv_filters = {}
    for p in participant_convs:
        conv = p.conversation
        if conv.is_group:
            conv_name = conv.name or ''
        else:
            other_user = other_user_map.get(conv.id)
            conv_name = other_user.username if other_user else ''
        conv_info[conv.id] = {
            'name': conv_name,
            'is_group': conv.is_group,
        }
        conv_filters[conv.id] = {
            'deleted_at': p.deleted_at,
            'joined_at': p.joined_at if conv.is_group else None,
        }

    conv_ids = list(conv_info.keys())
    if not conv_ids:
        return request_success(data={"results": [], "total": 0})

    deleted_msg_ids = set(MessageDeletion.objects.filter(user=req.user).values_list('message_id', flat=True))

    messages_qs = (
        Message.objects.filter(
            conversation_id__in=conv_ids,
            is_deleted=False,
            content_search__icontains=keyword,
        )
        .exclude(id__in=deleted_msg_ids)
        .select_related('sender')
        .order_by('-timestamp')
    )

    page_start = (page - 1) * page_size
    page_end = page_start + page_size
    paged_results = []
    total = 0
    scanned = 0
    scan_truncated = False

    for msg in messages_qs.iterator(chunk_size=200):
        scanned += 1
        if scanned > MAX_SEARCH_MESSAGES_SCAN:
            scan_truncated = True
            break

        f = conv_filters.get(msg.conversation_id)
        if f:
            if f['deleted_at'] and msg.timestamp <= f['deleted_at']:
                continue
            if f['joined_at'] and msg.timestamp < f['joined_at']:
                continue

        preview = msg.content_search or ''
        if not preview and msg.content:
            preview = decrypt_message(msg.content)

        if msg.sender is None:
            continue

        if page_start <= total < page_end:
            info = conv_info.get(msg.conversation_id, {})
            paged_results.append({
                "message_id": msg.id,
                "conversation_id": msg.conversation_id,
                "conversation_name": info.get('name', ''),
                "sender": {
                    "user_id": msg.sender.id,
                    "username": msg.sender.username,
                },
                "content": preview[:200],
                "timestamp": msg.timestamp.isoformat(),
            })
            if not count_total and page == 1 and len(paged_results) >= page_size:
                break
        total += 1

    return request_success(data={
        "results": paged_results,
        "total": total,
        "scan_truncated": scan_truncated,
    })