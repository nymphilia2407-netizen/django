# 后端 API 文档（完整版）

本系统为即时通讯（IM）后端，支持用户、好友、会话、群聊及 WebSocket 实时通信。

---

# 1. 通用规范

## 1.1 响应格式

### 成功

```json
{
    "code": 0,
    "info": "Succeed",
    "data": {}
}
```

### 失败

```json
{
    "code": <int>,
    "info": "<string>"
}
```

---

## 1.2 通用错误码

| code | 含义 | HTTP |
|------|------|------|
| -3 | Bad method | 405 |
| -2 | Invalid parameters | 400 |
| 2 | Invalid or expired JWT | 401 |
| 3 | Permission denied | 403 |

---

## 1.3 鉴权方式

所有受保护接口需携带：

```
Authorization: Bearer <JWT>
```

---

# 2. 用户模块 `/api/users/`

## 2.1 获取当前用户

GET `/api/users/me/`

### 响应

```json
{
    "user_id": 1,
    "username": "alice",
    "email": "xxx",
    "avatar": "",
    "birthday": null,
    "address": "",
    "signature": ""
}
```

---

## 2.2 更新用户信息

PUT `/api/users/me/`

### 请求体

```json
{
    "username": "...",
    "avatar": "...",
    "password": "...",
    "old_password": "...",
    "birthday": "YYYY-MM-DD | null"
}
```

### 规则

- 修改密码必须提供 `old_password`
- avatar ≤ 4MB（Base64）

---

## 2.3 删除用户

DELETE `/api/users/me/`

返回：`204 No Content`

---

# 3. 好友模块 `/api/friends/`

## 3.1 好友列表

GET `/api/friends/`

---

## 3.2 添加好友

POST `/api/friends/requests/`

```json
{
    "target_user_id": 2
}
```

获取当前申请（似乎在api文档之前，这个功能已经被实现了）
GET `/api/friends/requests/`

---

## 3.3 同意好友

POST `/api/friends/requests/<id>/accept/`

---

## 3.4 删除好友

DELETE `/api/friends/<id>/`

返回：204

---

# 4. 会话模块 `/api/conversations/`

## 4.1 会话列表

GET `/api/conversations/`

### 响应

```json
{
    "conversation_id": 1,
    "type": "private | group",
    "name": "...",
    "avatar": "...",
    "last_message": {
        "content": "...",
        "timestamp": "..."
    },
    "unread_count": 0,
    "is_pinned": false,
    "is_muted": false
}
```

---

## 4.2 修改设置

PUT `/api/conversations/<id>/settings/`

```json
{
    "is_pinned": true,
    "is_muted": false
}
```

---

## 4.3 获取消息

GET `/api/conversations/<id>/messages/`

### Query

| 参数 | 说明 |
|------|------|
| page | 页码 |
| page_size | 每页数量 |
| start_time | 时间筛选 |
| sender_id | 发送者筛选 |

---

## 4.4 删除聊天记录

DELETE `/api/conversations/<id>/messages/`

说明：仅删除当前用户视角

---

# 5. 群聊模块 `/api/groups/`

## ⚠️ 统一说明

- 群本质是 `Conversation(type=group)`
- 所有 ID 统一为：`conversation_id`

---

## 5.1 获取群列表

GET `/api/groups/`

---

## 5.2 创建群聊

POST `/api/groups/`

### 请求

```json
{
    "group_name": "Test",
    "member_ids": [2,3],
    "avatar": ""
}
```

### 规则

- member 必须是好友
- 不可包含自己
- 至少 1 人

### 响应

```json
{
    "conversation_id": 1,
    "group_name": "Test",
    "avatar": "",
    "owner_id": 1,
    "member_count": 3,
    "created_at": "..."
}
```

状态码：`201 Created`

---

## 5.3 群详情

GET `/api/groups/<id>/`

### 权限

- 必须是成员

### 响应

```json
{
    "conversation_id": 1,
    "group_name": "...",
    "avatar": "...",
    "owner_id": 1,
    "members": [
        {
            "user_id": 1,
            "username": "...",
            "avatar": "...",
            "is_owner": true,
            "is_self": true
        }
    ],
    "announcements": []
}
```

---

## 5.4 退出群聊

DELETE `/api/groups/<id>/members/me/`

### 规则

- 群主不能退出

### 响应

```json
{
    "conversation_id": 1
}
```

---

## 5.5 解散群

DELETE `/api/groups/<id>/`

### 权限

- 仅群主

---

## 5.6 邀请成员

POST `/api/groups/<id>/members/`

```json
{
    "user_ids": [2,3]
}
```

---

## 5.7 移除成员

DELETE `/api/groups/<id>/members/`

---

## 5.8 修改角色

PUT `/api/groups/<id>/members/`

```json
{
    "user_id": 2,
    "role": "admin | member | owner"
}
```

---

## 5.9 群头像

PUT `/api/groups/<id>/avatar/`

限制：≤ 6MB

---

## 5.10 群公告

POST `/api/groups/<id>/announcements/`

---

# 6. WebSocket

## 6.1 连接

```
ws://host/ws/chat/?token=<JWT>
```

---

## 6.2 服务器事件

### 初始化

```json
{
    "type": "init"
}
```

---

### 新消息

```json
{
    "type": "new_message",
    "data": {
        "conversation_id": 1,
        "sender": {},
        "content": "...",
        "timestamp": "..."
    }
}
```

---

### 群事件

```json
{
    "type": "group_sync",
    "data": {
        "action": "created | dissolved | mute_updated"
    }
}
```

---

### 好友请求

```json
{
    "type": "friend_request",
    "data": {
        "request_id": 42,
        "from_user_id": 3,
        "from_username": "bob",
    }
}
```
---

## 6.3 客户端事件

### 发送消息

```json
{
    "type": "send_message",
    "data": {
        "conversation_id": 1,
        "content": "...",
        "reply_to_id": null
    }
}
```

---

### 已读

```json
{
    "type": "read_message",
    "data": {
        "conversation_id": 1,
        "last_read_message_id": 123
    }
}
```

---

### 订阅房间

```json
{
    "type": "subscribe_room",
    "data": {
        "conversation_id": 5
    }
}
```

---