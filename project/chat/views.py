import json
from django.http import HttpRequest
from django.views.decorators.csrf import csrf_exempt

from utils.utils_request import BAD_METHOD, request_failed, request_success
from utils.utils_require import CheckRequire, require

@csrf_exempt
def conversation_list(req: HttpRequest):
    if req.method == "GET":
        # TODO: 获取私聊与群聊会话列表（包括未读数）
        return request_success(data=[])
    return BAD_METHOD

@csrf_exempt
def conversation_settings(req: HttpRequest, conv_id: int):
    if req.method == "PUT":
        # TODO: 设置会话免打扰、置顶
        return request_success()
    return BAD_METHOD

@csrf_exempt
def conversation_messages(req: HttpRequest, conv_id: int):
    if req.method == "GET":
        # TODO: 分页、筛选获取历史聊天记录
        return request_success(data=[])
    elif req.method == "DELETE":
        # TODO: 删除会话下的用户聊天记录
        return request_success()
    return BAD_METHOD

@csrf_exempt
def group_manage(req: HttpRequest):
    if req.method == "POST":
        # TODO: 创建群聊
        return request_success()
    return BAD_METHOD

@csrf_exempt
def group_detail(req: HttpRequest, group_id: int):
    if req.method == "GET":
        # TODO: 获取群基本信息
        return request_success(data={})
    return BAD_METHOD

@csrf_exempt
def group_members(req: HttpRequest, group_id: int):
    if req.method == "POST":
        # TODO: 邀请群成员
        return request_success()
    elif req.method == "PUT":
        # TODO: 设置成员角色
        return request_success()
    elif req.method == "DELETE":
        # TODO: 踢出群成员
        return request_success()
    return BAD_METHOD

@csrf_exempt
def group_quit(req: HttpRequest, group_id: int):
    if req.method == "DELETE":
        # TODO: 退出群聊
        return request_success()
    return BAD_METHOD

@csrf_exempt
def group_announcements(req: HttpRequest, group_id: int):
    if req.method == "POST":
        # TODO: 发布群公告
        return request_success()
    return BAD_METHOD
