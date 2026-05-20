import json
from django.db import IntegrityError
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import make_password
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpRequest, HttpResponse

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_jwt import generate_jwt_token, check_jwt_token
from utils.utils_require import CheckRequire, require
from .models import User

# 前端限制原图约 4MB；Base64 data URL 更长，这里限制整段字符串长度
MAX_AVATAR_DATA_URL_LEN = 6 * 1024 * 1024

@csrf_exempt
@CheckRequire
def register(req: HttpRequest):
    """用户注册"""
    if req.method != "POST":
        return BAD_METHOD
    
    body = json.loads(req.body.decode("utf-8"))
    username = require(body, "username", "string")
    password = require(body, "password", "string")
    email = require(body, "email", "string")

    # 检查用户名是否已存在
    if User.objects.filter(username=username).exists():
        return request_failed(1001, "Username already exists", status_code=400)
    
    # 检查邮箱是否已存在
    if User.objects.filter(email=email).exists():
        return request_failed(1002, "Email has been registered", status_code=400)

    avatar = body.get("avatar")
    if avatar is not None:
        if not isinstance(avatar, str):
            return request_failed(-2, "Invalid avatar", status_code=400)
        if len(avatar) > MAX_AVATAR_DATA_URL_LEN:
            return request_failed(-2, "Avatar data too large", status_code=400)
    else:
        avatar = ""

    # 创建用户，密码必须哈希后存储
    user = User.objects.create(
        username=username,
        password=make_password(password),
        email=email,
        avatar=avatar,
    )
    
    return JsonResponse({"code": 0, "info": "User created successfully"}, status=201)

@csrf_exempt
@CheckRequire
def login(req: HttpRequest):
    """用户登录"""
    if req.method != "POST":
        return BAD_METHOD
    
    body = json.loads(req.body.decode("utf-8"))
    email = require(body, "email", "string")
    password = require(body, "password", "string")
    
    user = User.objects.filter(email=email).first()
    
    if not user or not user.check_password(password):
        return request_failed(1003, "Invalid credentials", status_code=401)
        
    # 验证成功，生成 JWT
    token = generate_jwt_token({"user_id": user.id, "username": user.username})
    return request_success(data={
        "token": token,
        "user_id": user.id,
        "username": user.username,
        "avatar": user.avatar or "",
    })

@csrf_exempt
def logout(req: HttpRequest):
    """用户登出"""
    if req.method != "POST":
        return BAD_METHOD
    
    auth_header = req.headers.get('Authorization')
    if not auth_header or check_jwt_token(auth_header) is None:
        return request_failed(2, "Invalid or expired JWT", status_code=401)
        
    return JsonResponse({"code": 0, "info": "Succeed"})

@csrf_exempt
@CheckRequire
def user_profile(req: HttpRequest):
    """获取、修改或注销当前用户信息"""
    
    # 1. 检查 JWT
    auth_header = req.headers.get('Authorization')
    if not auth_header:
        return request_failed(2, "Authorization header missing", status_code=401)
        
    payload = check_jwt_token(auth_header)
    if payload is None:
        return request_failed(2, "Invalid or expired JWT", status_code=401)
    
    try:
        user = User.objects.get(id=payload['user_id'])
    except User.DoesNotExist:
        return request_failed(3, "Permission denied", status_code=403)

    # 2. 根据请求方法分别处理
    if req.method == "GET":
        return request_success(data={
            "user_id": user.id,
            "username": user.username,
            "email": user.email,
            "avatar": user.avatar or "",
            "birthday": user.birthday,
            "address": user.address,
            "signature": user.signature,
            "phone": user.phone or "",
        })
    
    if req.method == "PUT":
        body = json.loads(req.body.decode("utf-8"))

        old_password = body.get("old_password")
        new_password = body.get("password")
        new_email = body.get("email")
        email_changing = (
            new_email is not None
            and str(new_email).strip() != (user.email or "").strip()
        )

        if new_password and not old_password:
            return request_failed(-2, "Old password required to change password", status_code=400)

        if old_password and new_password:
            if not user.check_password(old_password):
                return request_failed(1004, "Invalid old password", status_code=400)
            user.password = make_password(new_password)
        elif old_password and not new_password:
            # 仅带 old_password、不带新密码时：要么是误请求，要么是「改邮箱」前的身份校验
            if not email_changing:
                return request_failed(-2, "New password required to change password", status_code=400)
            if not user.check_password(old_password):
                return request_failed(1004, "Invalid old password", status_code=400)

        new_username = body.get("username")
        if new_username:
            user.username = new_username

        if new_email:
            if User.objects.filter(email=new_email).exclude(id=user.id).exists():
                return request_failed(-2, "Invalid parameters", status_code=400)
            user.email = new_email

        new_avatar = body.get("avatar")
        if new_avatar is not None:
            if not isinstance(new_avatar, str):
                return request_failed(-2, "Invalid avatar", status_code=400)
            if len(new_avatar) > MAX_AVATAR_DATA_URL_LEN:
                return request_failed(-2, "Avatar data too large", status_code=400)
            user.avatar = new_avatar

        new_birthday = body.get("birthday")
        if new_birthday is not None:
            user.birthday = new_birthday

        new_address = body.get("address")
        if new_address is not None:
            user.address = new_address
            
        new_signature = body.get("signature")
        if new_signature is not None:
            user.signature = new_signature

        new_phone = body.get("phone")
        if new_phone is not None:
            user.phone = new_phone

        user.save()
        return JsonResponse({"code": 0, "info": "Profile updated"})

    if req.method == "DELETE":
        user.delete()
        return HttpResponse(status=204)

    return BAD_METHOD

@csrf_exempt
@CheckRequire
def search_users(req: HttpRequest):
    """搜索用户：支持 q（用户名模糊）或 email（邮箱精确，忽略大小写）；排除自己与已是好友的用户。"""
    if req.method != "GET":
        return BAD_METHOD

    auth_header = req.headers.get('Authorization')
    payload = check_jwt_token(auth_header) if auth_header else None
    if payload is None:
        return request_failed(2, "Invalid or expired JWT", status_code=401)

    user_id = payload.get('user_id')
    if not user_id:
        return request_failed(2, "Invalid or expired JWT", status_code=401)

    try:
        current_user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return request_failed(2, "Invalid or expired JWT", status_code=401)

    from friends.services.friend_service import FriendService

    email = (req.GET.get('email') or '').strip()
    keyword = (req.GET.get('q') or '').strip()

    if email:
        base = User.objects.filter(email__iexact=email)
    elif keyword:
        base = User.objects.filter(username__icontains=keyword)
    else:
        return request_success(data=[])

    friend_rows = FriendService.get_friends(current_user)
    friend_ids = [row["user"].id for row in friend_rows]
    users = list(
        base.exclude(id=current_user.id)
        .exclude(id__in=friend_ids)
        .order_by('username')[:50]
    )

    data = [
        {
            "user_id": u.id,
            "username": u.username,
            "avatar": getattr(u, "avatar", "") or "",
            "email": u.email or "",
            "signature": getattr(u, "signature", "") or "",
        }
        for u in users
    ]
    return request_success(data=data)