# Chat 模块开发文档

## 模块概述

`chat` 是 Django + Channels 实现的实时聊天应用，支持用户加入聊天室、发送/接收消息、已读回执等功能。模块同时提供 HTTP API 和 WebSocket 接口，满足即时通讯与历史消息查询需求。

---

## 文件结构与功能说明

### 1. `models.py` – 数据模型

定义了两个核心模型：

**ChatRoom（聊天室）**
- `users`：ManyToManyField 关联用户，表示聊天室的成员
- `created_at`：创建时间
- `is_group`：是否为群聊（预留字段，当前仅支持私聊场景）

**Message（消息）**
- `room`：外键指向 ChatRoom
- `sender`：外键指向发送用户
- `content`：文本内容
- `created_at`：发送时间
- `is_read`：是否已读（用于已读回执功能）

---

### 2. `admin.py` – 后台管理

简单注册了 `ChatRoom` 和 `Message` 模型到 Django Admin 站点，方便在后台查看和管理数据。

---

### 3. `consumers.py` – WebSocket 消费者

核心实时通信逻辑，基于 Django Channels 的 `AsyncWebsocketConsumer`。

#### 连接阶段 (`connect`)
- 从 `scope["user"]` 获取当前用户（由中间件注入）
- 未认证用户直接关闭连接
- 为用户创建个人组 `user_{user.id}`（用于后续可能的私信推送）
- 异步获取用户加入的所有聊天室 ID，并为每个房间加入 `room_{room_id}` 分组
- 接受连接，返回初始化成功消息

#### 断开连接 (`disconnect`)
- 从用户个人组和所有房间组中移除该通道

#### 接收消息 (`receive`)
- 解析 JSON，根据 `type` 字段调用对应的 `handle_xxx` 方法
- 支持的消息类型：
  - `send_message` → 发送消息
  - `read_message` → 已读回执

#### 消息发送处理 (`handle_send_message`)
- 校验 `conversation_id`（即房间 ID）和 `content`
- 调用 `save_message` 保存消息到数据库（同时检查用户是否有权在该房间发言）
- 若成功，构造消息 payload，并通过 `group_send` 广播到 `room_{room_id}` 组
- 组内所有在线成员会通过 `chat_message` 方法收到推送

#### 已读回执处理 (`handle_read_message`)
- 接收 `conversation_id` 和 `last_message_id`
- 调用 `mark_as_read` 将该房间内小于等于该 ID 且非自己发送的消息标记为已读

#### 数据访问辅助方法（异步转同步）
- `get_user_rooms`：获取用户所在房间 ID 列表
- `save_message`：保存消息，返回 Message 对象或 None
- `mark_as_read`：批量更新已读状态

---

### 4. `middleware.py` – WebSocket 认证中间件

`JWTAuthMiddleware` 用于在 WebSocket 握手时解析 JWT token，并将用户注入到 `scope["user"]` 中。

**工作流程**：
1. 从 WebSocket 的查询字符串（query string）中提取 `token` 参数
2. 使用 Django 的 `SECRET_KEY` 解码 JWT（算法 HS256）
3. 从 payload 中获取 `user_id`
4. 调用 `get_user` 异步查询用户对象（检查 `is_active`）
5. 若 token 失效、过期或用户不存在，则将 `AnonymousUser` 注入 scope
6. 继续执行后续的 consumer 逻辑

> 该中间件需在 `routing.py` 中配置使用。

---

### 5. `routing.py` – WebSocket 路由

定义了 WebSocket URL 模式：
- `ws/chat/` → 映射到 `ChatConsumer.as_asgi()`

客户端连接时需携带 token 作为查询参数，例如：`ws://example.com/ws/chat/?token=eyJhbG...`

---

### 6. `views.py` – HTTP API 视图

提供两个简单的 HTTP 端点，用于后备或历史消息获取。

| 函数 | 方法 | URL | 功能 |
|------|------|-----|------|
| `send_message` | POST | `/send/` | 通过 HTTP 发送消息（需登录，校验房间权限） |
| `get_messages` | GET | `/messages/<int:room_id>/` | 分页获取某个房间的消息记录（最新在前） |

**`send_message` 详情**：
- 从 POST 表单获取 `room_id` 和 `content`
- 校验用户是否在该房间内
- 创建消息并返回 JSON 响应（包含消息 ID、发送者、内容、时间）

**`get_messages` 详情**：
- 支持分页参数 `limit`（默认20）和 `offset`（默认0）
- 返回按 `-timestamp` 排序的消息列表（时间倒序）
- 响应包含 `room_id`, `count` 和 `messages` 数组

> 注意：`views.py` 中使用了 `timestamp` 字段，但模型实际字段为 `created_at`，存在笔误（会导致运行时错误）。应统一为 `created_at`。

---

### 7. `urls.py` – HTTP 路由配置

| URL 模式 | 视图函数 |
|----------|----------|
| `/send/` | `send_message` |
| `/messages/<int:room_id>/` | `get_messages` |

这些路由需包含在项目根 URL 配置中（通常以 `chat/` 为前缀）。

---

### 8. `apps.py` – 应用配置

标准配置类 `ChatConfig`：
- `default_auto_field = 'django.db.models.BigAutoField'`
- `name = 'chat'`

---

### 9. `tests.py` – 单元测试

当前为空文件，建议补充以下测试：
- 模型创建与关系测试
- WebSocket 连接认证及消息收发场景
- HTTP API 权限与分页测试

---

## 关键交互流程

### 发送消息（WebSocket）
1. 客户端建立 WebSocket 连接，附带 token
2. 连接成功后加入用户所在房间组
3. 客户端发送 `{"type":"send_message","data":{"conversation_id":1,"content":"Hello"}}`
4. 服务端保存消息，广播 `{"type":"new_message","data":{...}}` 给房间内所有成员
5. 房间内每个在线客户端的 `chat_message` 方法收到推送并展示

### 历史消息获取（HTTP）
客户端通过 `GET /chat/messages/1/?limit=20&offset=0` 获取历史记录，可结合 WebSocket 实现无缝聊天体验。

---

## 依赖与配置要求

- **Django Channels**：需在 `settings.py` 中配置 ASGI 应用，并正确设置 `CHANNEL_LAYERS`
- **认证**：依赖 JWT 中间件，需将 `JWTAuthMiddleware` 添加到 Channels 的 `get_asgi_application` 调用链中
- **用户模型**：使用 `settings.AUTH_USER_MODEL` 动态引用（支持自定义用户模型）

---

## 总结

`chat` 模块实现了完整的实时聊天功能，具备以下特点：

- **双通道支持**：WebSocket 用于实时推送，HTTP 用于历史消息拉取
- **安全可靠**：WebSocket 认证中间件保证用户身份，房间成员校验防止越权
- **功能丰富**：消息发送、已读回执、分页查询，为扩展群聊/私聊打下基础
- **易于集成**：模型设计清晰，与 Django 标准认证体系无缝协作

模块已预留群聊扩展能力（`is_group` 字段），可进一步实现创建群组、邀请成员等功能。