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
    # if User.objects.filter(username=username).exists():
    #    return request_failed(1001, "Username already exists", status_code=400)
    
    # 检查邮箱是否已存在
    if User.objects.filter(email=email).exists():
        return request_failed(1002, "Email has been registered", status_code=400)

    # 创建用户，密码必须哈希后存储
    user = User.objects.create(
        username=username,
        password=make_password(password),
        email=email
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
    
    # 假设使用邮箱登录，此时若使用默认 authenticate 可能需要修改 Backend 或者自行校验
    user = User.objects.filter(email=email).first()
    
    if not user or not user.check_password(password):
        return request_failed(1003, "Invalid credentials", status_code=401)
        
    # 验证成功，生成 JWT
    token = generate_jwt_token({"user_id": user.id, "username": user.username})
    return request_success(data={
        "token": token,
        "user_id": user.id,
        "username": user.username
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
            "avatar": user.avatar,
            "birthday": user.birthday,
            "address": user.address,
            "signature": user.signature
        })
    
    if req.method == "PUT":
        body = json.loads(req.body.decode("utf-8"))

        old_password = body.get("old_password")
        new_password = body.get("password")
        if new_password and not old_password:
            return request_failed(-2, "Old password required to change password", status_code=400)
        if old_password and not new_password:
            return request_failed(-2, "New password required to change password", status_code=400)
        if old_password and new_password:
            if not user.check_password(old_password):
                return request_failed(1004, "Invalid old password", status_code=400)
            user.password = make_password(new_password)

        new_username = body.get("username")
        if new_username:
            user.username = new_username

        new_email = body.get("email")
        if new_email:
            if User.objects.filter(email=new_email).exclude(id=user.id).exists():
                return request_failed(-2, "Invalid parameters", status_code=400)
            user.email = new_email

        new_avatar = body.get("avatar")
        if new_avatar is not None:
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
            
        user.save()
        return JsonResponse({"code": 0, "info": "Profile updated"})

    if req.method == "DELETE":
        user.delete()
        return HttpResponse(status=204)

    return BAD_METHOD

@csrf_exempt
@CheckRequire
def search_users(req: HttpRequest):
    """搜索用户"""
    if req.method != "GET":
        return BAD_METHOD
        
    auth_header = req.headers.get('Authorization')
    if not auth_header or check_jwt_token(auth_header) is None:
        return request_failed(2, "Invalid or expired JWT", status_code=401)
        
    keyword = req.GET.get('q', '')
    users = User.objects.filter(username__icontains=keyword) if keyword else []
    
    data = [
        {
            "user_id": u.id,
            "username": u.username,
            "avatar": getattr(u, "avatar", "") or "",
            "signature": getattr(u, "signature", "") or ""
        }
        for u in users
    ]
    return request_success(data=data)