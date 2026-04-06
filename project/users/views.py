from django.shortcuts import render
import json
from django.http import HttpRequest
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import make_password

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require
from utils.utils_jwt import generate_jwt_token, check_jwt_token
from .models import User

@CheckRequire
def register(req: HttpRequest):
    """用户注册"""
    if req.method != "POST":
        return BAD_METHOD
    
    body = json.loads(req.body.decode("utf-8"))
    username = require(body, "username", "string")
    password = require(body, "password", "string")
    email = require(body, "email", "string")

    # 检查用户名和邮箱是否已存在
    if User.objects.filter(username=username).exists():
        return request_failed(1001, "Username already exists")
    if User.objects.filter(email=email).exists():
        return request_failed(1002, "Email has been registered")

    # 创建用户，密码必须哈希后存储
    user = User.objects.create(
        username=username,
        password=make_password(password),
        email=email
    )
    
    return request_success({"message": "User created successfully"})


@CheckRequire
def login(req: HttpRequest):
    """用户登录"""
    if req.method != "POST":
        return BAD_METHOD
    
    body = json.loads(req.body.decode("utf-8"))
    email = require(body, "email", "string")
    password = require(body, "password", "string")
    
    # 使用 Django 内置的 authenticate 进行验证
    user = authenticate(req, username=email, password=password)
    
    if user:
        # 验证成功，生成 JWT
        token = generate_jwt_token({"user_id": user.id, "username": user.username})
        return request_success(data={
            "token": token,
            "user_id": user.id,
            "username": user.username,
            "avatar": user.avatar
        })
    else:
        # 验证失败
        return request_failed(1003, "Invalid credentials", status_code=401)

@CheckRequire
def user_profile(req: HttpRequest):
    """获取或修改当前用户信息"""
    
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
            "avatar": user.avatar
        })
    
    if req.method == "PUT":
        body = json.loads(req.body.decode("utf-8"))
        new_username = body.get("username")
        new_avatar = body.get("avatar")

        if new_username:
            # 检查新用户名是否已存在（排除自己）
            if User.objects.filter(username=new_username).exclude(id=user.id).exists():
                return request_failed(1001, "Username already exists")
            user.username = new_username
        
        if new_avatar is not None:
            user.avatar = new_avatar
            
        user.save()
        return request_success(data={"message": "Profile updated"})

    return BAD_METHOD
