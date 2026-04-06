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

-   **通用错误码**:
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
    -   **405 Method Not Allowed**:
        -   `{"code": -3, "info": "Bad method"}`

### 2.2 用户登录

-   **URL**: `/api/auth/login`
-   **Method**: `POST`
-   **描述**: 用户登录并获取 JWT。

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
            "avatar": "https://example.com/avatar.jpg"
        }
    }
    ```

### 3.2 修改当前用户信息

-   **URL**: `/api/users/me`
-   **Method**: `PUT`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 更新当前登录用户的个人信息。

=== "请求体"
    ```json
    {
        "username": "new_username",
        "avatar": "https://example.com/new_avatar.jpg"
    }
    ```

=== "成功响应 (200 OK)"
    ```json
    {
        "code": 0,
        "info": "Profile updated"
    }
    ```

---

## 4. 好友关系模块 (`/api/friends/`)

### 4.1 获取好友列表

-   **URL**: `/api/friends`
-   **Method**: `GET`
-   **鉴权**: `Authorization: Bearer <token>`
-   **描述**: 获取当前用户的所有好友列表。

=== "成功响应 (200 OK)"
    ```json
    {
        "code": 0,
        "info": "Succeed",
        "data": [
            {
                "user_id": 2,
                "username": "friend1",
                "avatar": "..."
            },
            {
                "user_id": 3,
                "username": "friend2",
                "avatar": "..."
            }
        ]
    }
    ```

---
## 5. 会话与消息模块 (WebSocket)

-   **URL**: `ws://yourdomain.com/ws/chat/`
-   **描述**: 通过 WebSocket 进行实时消息交互。

### 5.1 连接建立

客户端通过 `ws://.../?token=<JWT>` 发起连接。后端在 `connect` 时验证 JWT，验证失败则关闭连接。

### 5.2 消息格式

-   **下行消息 (Server -> Client)**:
    -   **新消息**: `{ "type": "new_message", "data": { ... } }`
    -   **错误通知**: `{ "type": "error", "message": "..." }`

-   **上行消息 (Client -> Server)**:
    -   **发送消息**: `{ "type": "send_message", "data": { "conversation_id": ..., "content": "..." } }`
    -   **标记已读**: `{ "type": "read_message", "data": { "conversation_id": ..., "last_message_id": ... } }`
