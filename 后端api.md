# 后端 API 文档

本文档详细定义了即时通讯系统后端的 API 接口，包括请求方法、URL、请求体、响应格式以及错误码。

## 1. 通用响应格式

### 成功响应

所有成功的请求都将返回 `200 OK` 或 `201 Created` 等 `2xx` 状态码，并遵循以下 JSON 格式：

```json
{
    "code": 0,
    "info": "Succeed",
    "data": { ... } // `data` 字段可选，包含返回的具体数据
}
```

### 错误响应

所有失败的请求都将返回 `4xx` 或 `5xx` 的 HTTP 状态码，并遵循以下 JSON 格式：

```json
{
    "code": <error_code>,
    "info": "<error_message>"
}

```

-  **通用错误码**:
    -   `code: -3`, `info: "Bad method"` (HTTP 状态码 `405`)
    -   `code: -2`, `info: "Invalid parameters"` (HTTP 状态码 `400`)
    -   `code: 2`, `info: "Invalid or expired JWT"` (HTTP 状态码 `401`)
    -   `code: 3`, `info: "Permission denied"` (HTTP 状态码 `403`)

---

## 2. 用户认证模块 (`/api/auth/`)

### 2.1 用户注册

-   **URL**: `/api/auth/register`
-   **Method**: `POST`
-   **描述**: 创建一个新用户。

=== "请求体"
```json
    {
        "username": "newuser",
        "email": "user@example.com",
        "password": "a_strong_password"
    }
```

=== "成功响应 (201 Created)"
```json
    {
        "code": 0,
        "info": "User created successfully"
    }
```

=== "错误响应"
    -   **400 Bad Request**:
        -   `{"code": 1001, "info": "Username already exists"}`
        -   `{"code": 1002, "info": "Email has been registered"}`
        -   `{"code": -2, "info": "Invalid parameters"}`

### 2.2 用户登录

-   **URL**: `/api/auth/login`
-   **Method**: `POST`
-   **描述**: 用户登录并获取 JWT。登录后客户端应通过 WebSocket 同步离线消息。

=== "请求体"
```json
    {
        "email": "user@example.com",
        "password": "a_strong_password"
    }
```

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": {
            "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
            "user_id": 1,
            "username": "newuser"
        }
    }
```

=== "错误响应"
    -   **401 Unauthorized**:
        -   `{"code": 1003, "info": "Invalid credentials"}`
        -   `{"code": 1005, "info": "Email does not exist"}`

### 2.3 用户登出

-   **URL**: `/api/auth/logout`
-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 用户登出。前端清除本地 token，后端可加黑名单。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed"
    }
```

---

## 3. 用户管理模块 (`/api/users/`)

### 3.1 获取当前用户信息

-   **URL**: `/api/users/me`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取当前登录用户自己的详细信息。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": {
            "user_id": 1,
            "username": "newuser",
            "email": "user@example.com",
            "avatar": "https://example.com/avatar.jpg",
            "birthday": "2000-01-01",
            "address": "Some city, Some street",
            "signature": "Hello world!"
        }
    }
```

### 3.2 修改当前用户信息

-   **URL**: `/api/users/me`
-   **Method**: `PUT`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 更新当前登录用户的个人信息。修改密码时必须提供旧密码进行验证。

=== "请求体"
```json
    {
        "username": "new_username",
        "avatar": "https://example.com/new_avatar.jpg",
        "password": "new_strong_password",
        "old_password": "a_strong_password",
        "birthday": "2000-01-02",
        "address": "Another city",
        "signature": "A new signature"
    }
```

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Profile updated"
    }
```

=== "错误响应"
    -   **400 Bad Request**:
        -   `{"code": 1004, "info": "Invalid old password"}`

### 3.3 注销当前用户

-   **URL**: `/api/users/me`
-   **Method**: `DELETE`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 注销当前用户，删除用户及其所有相关数据。

=== "成功响应 (204 No Content)"
    无返回体。

### 3.4 搜索用户

-   **URL**: `/api/users/search?q=<keyword>`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 根据关键字搜索用户。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": [
            {
                "user_id": 2,
                "username": "target_user",
                "avatar": "...",
                "signature": "..."
            }
        ]
    }
```

---

## 4. 好友关系模块 (`/api/friends/`)

### 4.1 获取好友列表

-   **URL**: `/api/friends`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取当前用户的所有好友列表及所在分组。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": [
            {
                "user_id": 2,
                "username": "friend1",
                "avatar": "...",
                "tag": "家人"
            }
        ]
    }
```

### 4.2 发送好友请求

-   **URL**: `/api/friends/requests`
-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 向目标用户发送好友请求。

=== "请求体"
```json
    {
        "target_user_id": 2
    }
```

=== "成功响应 (202 Accepted)"
```json
    {
        "code": 0,
        "info": "Friend request sent"
    }
```

### 4.3 查看收到的好友请求

-   **URL**: `/api/friends/requests`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取当前用户收到的所有待处理好友请求。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": [
            {
                "request_id": 1,
                "from_user": {
                    "user_id": 2,
                    "username": "friend1",
                    "avatar": "..."
                }
            }
        ]
    }
```

### 4.4 同意好友请求

-   **URL**: `/api/friends/requests/<request_id>/accept`
-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 同意某条好友请求，创建双向好友关系。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Friend accepted"
    }
```

### 4.5 更改好友分组

-   **URL**: `/api/friends/<friend_id>/group`
-   **Method**: `PUT`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 允许用户对自己的好友重命名分组。

=== "请求体"
```json
    {
        "tag": "同学"
    }
```

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed"
    }
```

### 4.6 删除好友

-   **URL**: `/api/friends/<friend_id>`
-   **Method**: `DELETE`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 删除与指定id的双向好友关系记录。

=== "成功响应 (204 No Content)"
    无返回体。


### 4.7 获取好友信息

-   **URL**: `/api/friends/<friend_id>/info`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取指定好友的相关个人信息。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": {
            "user_id": 1,
            "username": "newuser",
            "email": "user@example.com",
            "avatar": "https://example.com/avatar.jpg",
            "birthday": "2000-01-01",
            "address": "Some city, Some street",
            "signature": "Hello world!",
            "tag": "同学"
        }
    }
```


---

## 5. 会话与历史消息模块 (`/api/conversations/`)

### 5.1 获取会话列表与未读数

-   **URL**: `/api/conversations/`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取私聊与群聊会话列表，包括未读计数、免打扰与置顶状态。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": [
            {
                "conversation_id": 1,
                "type": "private",
                "name": "friend1",
                "avatar": "...",
                "last_message": {
                    "content": "好的",
                    "timestamp": "..."
                },
                "unread_count": 3,
                "is_pinned": true,
                "is_muted": false
            },
            {
                "conversation_id": 2,
                "type": "group",
                "name": "技术交流群",
                "avatar": "...",
                "member_count": "3",
                "last_message": {
                    "content": "收到！",
                    "timestamp": "..."
                },
                "unread_count": 10,
                "is_pinned": false,
                "is_muted": false
            }
        ]
    }
```

### 5.2 修改会话设​置

-   **URL**: `/api/conversations/<id>/settings`
-   **Method**: `PUT`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 允许用户设置在会话列表中将部分会话置顶显示，或设置消息免打扰。

=== "请求体"
```json
    {
        "is_pinned": true,
        "is_muted": false
    }
```

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed"
    }
```

### 5.3 获取聊天记录

-   **URL**: `/api/conversations/<id>/messages?start_time=...&sender_id=...&page=1&page_size=20`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 分页获取、通过时间/发送成员筛选历史消息。消息体内含 `reply_count` (被几条消息回复) 与 `reply_to` (回复的哪条消息)。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": {
            "messages": [
                {
                    "message_id": 123,
                    "sender": { "user_id": 1, "username": "me", "avatar": "..." },
                    "content": "Hello",
                    "timestamp": "...",
                    "reply_to": null,
                    "reply_count": 1
                },
                {
                    "message_id": 124,
                    "sender": { "user_id": 2, "username": "friend1", "avatar": "..." },
                    "content": "Hi, there!",
                    "timestamp": "...",
                    "reply_to": {
                        "message_id": 123,
                        "sender_username": "me",
                        "content": "Hello"
                    },
                    "reply_count": 0
                }
            ],
            "total_pages": 5,
            "current_page": 1
        }
    }
```

### 5.4 删除聊天记录

-   **URL**: `/api/conversations/<id>/messages`
-   **Method**: `DELETE`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 删除当前用户在该会话下的聊天记录（逻辑删除，对其他用户不可见）。

=== "成功响应 (204 No Content)"
    无返回体。

---

## 6. 群聊管理模块 (`/api/groups/`)

### 6.1 创建群聊

-   **URL**: `/api/groups/`
-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 允许用户从好友列表中选取部分好友创建群聊。发起人默认成为 `owner`。

=== "请求体"
```json
    {
        "group_name": "New Group",
        "member_ids": [2, 3, 4]
    }
```

=== "成功响应 (201 Created)"
```json
    {
        "code": 0,
        "info": "Group created",
        "data": {
            "conversation_id": 3,
            "group_name": "New Group"
        }
    }
```

### 6.2 获取群详细信息与历史公告

-   **URL**: `/api/groups/<id>`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 展示当前群的群聊名称、群成员列表及历史群公告等信息。

=== "成功响应 (200 OK)"
```json
    {
        "code": 0,
        "info": "Succeed",
        "data": {
            "group_name": "New Group",
            "members": [
                { "user_id": 1, "username": "me", "role": "owner" },
                { "user_id": 2, "username": "friend1", "role": "member" }
            ],
            "announcements": [
                { "author_username": "me", "content": "欢迎大家", "created_at": "..." }
            ]
        }
    }
```

### 6.3 成员管理

-   **URL**: `/api/groups/<id>/members`
-   **描述**: 包含邀请好友、移除成员、设置管理员、转让群主等功能。

#### 6.3.1 邀请好友入群

-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **逻辑**: 普通成员可邀请，邀请后需群主/管理员审核。

=== "请求体"
```json
    {
        "user_ids": [5, 6]
    }
```

#### 6.3.2 移除群成员

-   **Method**: `DELETE`
-   **鉴权**: `Authorization: Bearer <token>`
-   **逻辑**: 群主可移除任何人，管理员可移除普通成员。

=== "请求体"
```json
    {
        "user_id": 5
    }
```

#### 6.3.3 权限变更 (设置管理员/转让群主)

-   **Method**: `PUT`
-   **鉴权**: `Authorization: Bearer <token>`
-   **逻辑**: 仅群主可操作。

=== "请求体"
```json
    {
        "user_id": 2,
        "role": "admin" // or "owner"
    }
```

### 6.4 退出群聊

-   **URL**: `/api/groups/<id>/members/me`
-   **Method**: `DELETE`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 群成员自由退出群聊。

=== "成功响应 (204 No Content)"
    无返回体。

### 6.5 发布群公告

-   **URL**: `/api/groups/<id>/announcements`
-   **Method**: `POST`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 群主与群管理员发布全体公告。

=== "请求体"
```json
    {
        "content": "本周日团建活动！"
    }
```

=== "成功响应 (201 Created)"
```json
    {
        "code": 0,
        "info": "Announcement published"
    }
```

---
## 7. 会话与消息模块 (WebSocket)

-   **URL**: `ws://yourdomain.com/ws/chat/`
-   **描述**: 通过 WebSocket 进行实时消息交互。

### 7.1 连接建立

客户端通过 `ws://.../?token=<JWT>` 发起连接。后端在 `connect` 时验证 JWT，验证失败则关闭连接。

### 7.2 消息格式

-   **下行消息 (Server -> Client)**:
    -   **离线消息同步**: 连接成功后，服务器主动推送所有离线消息（格式可以是一个 message 列表）：
        `{ "type": "offline_messages", "data": [ { ...message_info }, ... ] }`
    -   **新消息**: 
        ```json
        { 
            "type": "new_message", 
            "data": { 
                "message_id": 123, 
                "conversation_id": 10,
                "sender": { "user_id": 2, "username": "friend1", "avatar": "..." },
                "content": "Hello", 
                "timestamp": "2023-11-20T10:20:30Z",
                "reply_to": null
            } 
        }
        ```
    -   **错误通知**: `{ "type": "error", "message": "error reason here" }`
    -   **好友请求**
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

-   **上行消息 (Client -> Server)**:
    -   **发送消息**: 
        ```json
        { 
            "type": "send_message", 
            "data": { 
                "conversation_id": 10, 
                "content": "这是一条新消息",
                "reply_to_id": 123 // or null
            } 
        }
        ```
    -   **标记已读**: 
        ```json
        { 
            "type": "read_message", 
            "data": { 
                "conversation_id": 10,
                "last_read_message_id": 123 
            } 
        }
        ```
        服务器接收到此消息后，将更新该用户在 `ConversationParticipant` 中的 `last_read_message_id`，并可能以此结算未读数。