# `chat` 模块开发文档

本文档详细说明 `chat` 应用模块的设计与实现，涵盖会话管理、消息收发、群聊功能、实时通信及相关 API。供开发、测试与维护参考。

## 1. 模块概述

`chat` 模块是即时通讯系统的消息核心，负责私聊与群聊的全生命周期管理。主要功能包括：

1.  **会话列表与设置**：查询用户参与的所有会话，支持置顶、免打扰等个人设置。
2.  **历史消息**：分页拉取聊天记录，支持按时间、发送者筛选，并提供已读游标。
3.  **实时消息**：通过 WebSocket 实现消息的即时收发、已读回执、群通知。
4.  **群聊管理**：创建群聊（需好友关系）、上传群头像、查看群详情、成员管理（邀请、移除、角色变更）、退出/解散群聊。
5.  **邀请审核**：普通成员发起邀请需管理员审核，群主/管理员可直接邀请。
6.  **群公告**：群主/管理员发布公告。
7.  **成员禁言**：群主或管理员可对普通成员设置/解除禁言（含时间校验和权限控制）。
8.  **实时同步**：群创建、头像更新、禁言、解散等事件通过 Channels 实时推送到在线成员。

本模块遵循 RESTful 风格设计 HTTP API，并结合 Django Channels 提供 WebSocket 长连接通信。所有接口返回统一 JSON 格式。

---

## 2. 数据模型 (`models.py`)

- **路径**: `chat/models.py`

### 2.1 `Conversation` – 会话

| 字段          | 类型            | 描述                                 |
| ------------- | --------------- | ------------------------------------ |
| `id`          | `AutoField`     | 主键                                 |
| `is_group`    | `BooleanField`  | 是否为群聊（默认 `False` 私聊）      |
| `name`        | `CharField`     | 群聊名称，私聊可为空                 |
| `avatar`      | `TextField`     | 会话头像（群聊可自定义，存储 URL）   |
| `created_at`  | `DateTimeField` | 创建时间（自动）                     |

- 私聊会话不设 `name`，展示时使用对方用户名。

### 2.2 `ConversationParticipant` – 会话成员与设置

| 字段                    | 类型           | 描述                                       |
| ----------------------- | -------------- | ------------------------------------------ |
| `conversation`          | `ForeignKey`   | 关联的会话                                 |
| `user`                  | `ForeignKey`   | 用户                                       |
| `role`                  | `CharField`    | 角色：`owner`, `admin`, `member`           |
| `is_muted`              | `BooleanField` | 是否全局免打扰（旧字段，与新禁言共存）     |
| `is_pinned`             | `BooleanField` | 是否置顶                                   |
| `last_read_message_id`  | `BigIntegerField` | 已读游标（记录最后一条已读消息的 id）    |
| `muted_until`           | `DateTimeField` | 禁言截至时间（`NULL` 表示未禁言）          |

- `unique_together = ('conversation', 'user')` 保证同一用户在同一会话中唯一。
- **禁言规则**：仅对群聊生效，`muted_until > now` 表示处于禁言状态；该状态会影响 `consumers.py` 中的发送消息检查。

### 2.3 `Message` – 聊天记录

| 字段           | 类型           | 描述                                       |
| -------------- | -------------- | ------------------------------------------ |
| `conversation` | `ForeignKey`   | 所属会话                                   |
| `sender`       | `ForeignKey`   | 发送者（可为 `NULL`，如系统消息）          |
| `content`      | `TextField`    | 消息内容                                   |
| `timestamp`    | `DateTimeField`| 发送时间（自动）                           |
| `reply_to`     | `ForeignKey('self')` | 引用的被回复消息（可为空）           |
| `is_deleted`   | `BooleanField` | 逻辑删除标记                               |
| `reply_count`  | `PositiveIntegerField` | 该消息被回复次数                     |

- 当新消息引用某条消息时，该消息的 `reply_count` 会加一（在 `save_message` 中原子更新）。

### 2.4 `GroupAnnouncement` – 群公告

| 字段           | 类型           | 描述               |
| -------------- | -------------- | ------------------ |
| `conversation` | `ForeignKey`   | 所属群聊           |
| `author`       | `ForeignKey`   | 发布者（可为空）   |
| `content`      | `TextField`    | 公告内容           |
| `created_at`   | `DateTimeField`| 创建时间（自动）   |

### 2.5 `GroupInvitation` – 邀请与审核

| 字段        | 类型         | 描述                                      |
| ----------- | ------------ | ----------------------------------------- |
| `group`     | `ForeignKey` | 目标群聊                                  |
| `inviter`   | `ForeignKey` | 邀请人                                    |
| `invitee`   | `ForeignKey` | 被邀请人                                  |
| `status`    | `CharField`  | 状态：`pending`, `accepted`, `rejected`   |
| `created_at`| `DateTimeField` | 创建时间                               |

- `unique_together = ('group', 'invitee')` 防止重复邀请。

---

## 3. HTTP API 视图 (`views.py`)

- **路径**: `chat/views.py`

所有视图均使用自定义装饰器 `@jwt_required` 进行身份验证（从 `Authorization: Bearer <token>` 中解析 JWT），并返回统一格式：

- 成功：`{"code": 0, "info": "...", "data": ...}`
- 失败：`{"code": <错误码>, "info": "..."}`

### 3.1 会话列表 – `conversation_list`

- **方法**: `GET`
- **功能**: 返回当前用户参与的所有会话，按置顶优先、最后消息时间倒序排列。
- **逻辑**:
  1. 获取所有 `ConversationParticipant` 记录。
  2. 计算未读消息数（排除自身发送的消息，统计 `id > last_read_message_id` 的记录）。
  3. 获取每个会话的最后一条消息内容与时间。
  4. 私聊：显示对方用户名、头像、`other_user_id`；若双方已不是好友则不显示。
  5. 群聊：显示群名、群头像。
  6. 结果排序：`_conversation_list_sort_key` 保证类型安全（时间统一为浮点数）。
- **数据字段**: `conversation_id`, `type`, `is_pinned`, `is_muted`, `unread_count`, `last_message`, `name`, `avatar` 等。

### 3.2 会话设置 – `conversation_settings`

- **方法**: `PUT`
- **参数**: `conv_id`（路径），`is_pinned`, `is_muted`（可选）
- **功能**: 更新当前用户在该会话的置顶/免打扰状态。

### 3.3 历史消息 – `conversation_messages`

- **方法**: `GET` / `DELETE`
- **参数**: `conv_id`（路径），查询参数 `start_time`, `sender_id`, `page`, `page_size`
- **逻辑**:
  1. 验证参与者身份。
  2. `GET`：构建查询，支持时间过滤、发送者过滤，按时间倒序分页返回。
  3. 预加载 `sender` 与 `reply_to__sender`，消息结构包含 `reply_to` 对象（含 `message_id`, `sender_username`, `content`）和 `reply_count`。
  4. `DELETE`：返回 204（当前为简化实现）。
- **注意**：翻页超出范围时返回空列表但保留 `current_page`。

### 3.4 群聊管理

#### 3.4.1 创建群聊 – `group_manage` (POST)

- **方法**: `POST`
- **请求体**: `group_name`, `member_ids` (必须为好友列表), `client_request_id`（可选，用于幂等）
- **幂等机制**: 若提供 `client_request_id`，在 Redis 中缓存 120 秒，重复请求返回同一群 ID。
- **逻辑**: 校验好友关系后创建 `Conversation(is_group=True)`，群主为创建者，其他成员为 `member`。通过 `broadcast_group_sync` 推送 `created` 事件。
- **返回**: `conversation_id`, `group_name`, `avatar` (初始为空)

#### 3.4.2 上传群头像 – `group_avatar`

- **方法**: `PUT`
- **权限**: 仅群主
- **逻辑**: 接收 `avatar` 字符串（限制最大长度 6 MB Base64），更新 `Conversation.avatar` 并推送 `avatar_updated`。

#### 3.4.3 群详情 – `group_detail` (GET/DELETE)

- **方法**: `GET` / `DELETE`
- **GET**: 返回群名、头像、成员列表（含禁言状态 `is_muted`, `muted_until`）、公告列表（含作者）。
- **DELETE**: 解散群聊；仅群主可操作，删除会话及所有关联数据后广播 `group_dissolved`。

#### 3.4.4 成员管理 – `group_members`

- **方法**: `POST` (邀请), `DELETE` (移除), `PUT` (变更角色)
- **POST**:
  - 群主/管理员：直接添加成员（若存在待审核邀请则标记为已接受）。
  - 普通成员：生成 `pending` 邀请，返回 `invitation_ids`。
- **DELETE**: 仅群主/管理员可移除成员；管理员只能移除 `member`。
- **PUT**: 仅群主可变更角色。支持转让群主（原群主自动降为 `admin`）。

#### 3.4.5 退出群聊 – `group_quit`

- **方法**: `DELETE`
- **限制**: 群主若为唯一成员则可退出；否则需先转让。

#### 3.4.6 群公告 – `group_announcements`

- **方法**: `POST`
- **权限**: 群主/管理员
- **逻辑**: 创建公告并返回 201。

#### 3.4.7 邀请审核 – `process_invitation`

- **方法**: `PUT` / `PATCH`
- **权限**: 管理员/群主
- **参数**: `action` (`accept` / `reject`)
- **逻辑**: 接受时将邀请状态改为 `accepted` 并加入群成员；拒绝则标记为 `rejected`。

#### 3.4.8 邀请列表 – `group_invitations`

- **方法**: `GET`
- **权限**: 管理员/群主
- **参数**: `?status=pending`（默认）可查不同状态邀请。

#### 3.4.9 成员禁言 – `group_mute_member`

- **方法**: `PATCH`
- **权限**: 群主/管理员；管理员只能禁言普通成员。
- **限制**: 不可禁言自己，`muted_until` 必须为未来时间（或 `null` 解禁）。
- **逻辑**: 更新 `muted_until` 并广播 `mute_updated`。

---

## 4. URL 路由 (`urls.py`)

- **路径**: `chat/urls.py`

路由分为两组，均挂载于 `/api/` 下：

### 会话相关

| 完整路径 | 视图函数 | 方法 | 描述 |
| -------- | -------- | ---- | ---- |
| `/api/conversations/` | `conversation_list` | GET | 会话列表 |
| `/api/conversations/<id>/settings/` | `conversation_settings` | PUT | 更新会话设置 |
| `/api/conversations/<id>/messages/` | `conversation_messages` | GET / DELETE | 历史消息 |

### 群组相关

| 完整路径 | 视图函数 | 方法 | 描述 |
| -------- | -------- | ---- | ---- |
| `/api/groups/` | `group_manage` | POST | 创建群聊 |
| `/api/groups/<id>/avatar/` | `group_avatar` | PUT | 上传群头像 |
| `/api/groups/<id>/` | `group_detail` | GET / DELETE | 群详情 / 解散 |
| `/api/groups/<id>/members/` | `group_members` | POST / DELETE / PUT | 邀请/移除/角色变更 |
| `/api/groups/<id>/members/me/` | `group_quit` | DELETE | 退出群聊 |
| `/api/groups/<id>/members/<uid>/mute/` | `group_mute_member` | PATCH | 禁言/解禁 |
| `/api/groups/<id>/announcements/` | `group_announcements` | POST | 发布公告 |
| `/api/groups/<id>/invitations/` | `group_invitations` | GET | 获取邀请列表 |
| `/api/groups/<id>/invitations/<inv_id>/` | `process_invitation` | PUT / PATCH | 审核邀请 |

---

## 5. WebSocket 消费者 (`consumers.py`)

- **路径**: `chat/consumers.py`
- **类**: `ChatConsumer(AsyncWebsocketConsumer)`
- **连接路径**: `ws/chat/`（需要携带查询参数 `?token=<jwt>` 进行认证）

### 5.1 连接建立 (`connect`)

1. 通过 `JWTAuthMiddleware` 将用户信息注入 `scope["user"]`。
2. 未认证用户直接关闭连接。
3. 加入个人级通道 `user_{user.id}`（用于接收系统推送）。
4. 查询用户所有会话，加入房间级通道 `room_{conversation_id}`。
5. 发送初始化消息 `{"type": "init"}`。

### 5.2 接收消息 (`receive`)

解析 JSON，根据 `type` 分发：

| type | 处理方法 | 说明 |
| ---- | -------- | ---- |
| `send_message` | `handle_send_message` | 发送消息 |
| `read_message` | `handle_read_message` | 更新已读游标 |
| `subscribe_room` | `handle_subscribe_room` | 动态加入房间（鉴权） |

### 5.3 发送消息流程

1. 校验 `conversation_id` 与 `content`，检查禁言状态。
2. 原子保存消息（增加 `reply_count`）。
3. 向 `room_{conv_id}` 广播 `chat_message` 事件，格式：
```json
{
  "type": "new_message",
  "data": {
    "message_id": ...,
    "sender": {"user_id": ..., "username": ..., "avatar": ...},
    "content": "...",
    "timestamp": "...",
    "reply_to": { ... } | null,
    "client_id": "..."
  }
}
```

## 5.4 已读回执

- 更新 `last_read_message_id`，不广播（仅个人操作）。

## 5.5 其他事件

消费者可接收并转发服务端推送的 `group_sync` 事件（如群创建、头像更新、禁言等），直接透明转发给客户端。

## 6. WebSocket 认证中间件 (`middleware.py`)

- **路径**: `chat/middleware.py`
- **类**: `JWTAuthMiddleware(BaseMiddleware)`

从 WebSocket 连接查询参数中提取 `token`，调用通用 JWT 校验函数 `check_jwt_token` 获取 `user_id`，再通过 `get_user` 异步获取用户对象。若校验失败则赋予 `AnonymousUser`。该设计与 HTTP 接口保持一致。

## 7. 实时通知 (`ws_notify.py`)

- **路径**: `chat/ws_notify.py`
- **函数**: `broadcast_group_sync(member_user_ids, payload)`

该工具函数利用 Channels 的 `group_send`，向指定用户（通过 `user_{id}` group）发送 `group_sync` 类型消息。消息内容 `payload` 包含 `action` 等字段，由消费者原样推送给客户端。用于实时同步群创建、头像更新、禁言状态、群解散等事件。

## 8. 单元测试 (`tests.py`)

- **路径**: `chat/tests.py`
- **测试类**: `ChatAPITestCase(TestCase)`

完整覆盖 HTTP API 端到端逻辑，包含 **30+** 测试用例，主要覆盖：

- **会话列表**：未读数、排序、`avatar` 为空字符串。
- **会话设置**：置顶、免打扰。
- **历史消息**：分页、筛选、`reply_to` 对象结构。
- **消息删除**：返回 204。
- **群聊创建**：好友校验、非好友拒绝、头像上传与权限、幂等创建。
- **群详情**：公告作者、成员禁言状态。
- **邀请流程**：群主/管理员直邀、普通成员生成待审核邀请、审核接受/拒绝。
- **成员管理**：移除、角色提升、群主转让（原群主降为 `admin`）。
- **退出群聊**：普通成员退出、群主限制。
- **群公告**：发布权限。
- **禁言**：设置/解除、管理员能禁言普通成员、管理员不能禁言管理员/群主、时间格式校验、过去时间拒绝、自我禁言拒绝、未认证/非成员拒绝。
- **解散群聊**：群主解散与级联删除、非群主拒绝。
- **邀请列表**：管理员查看、普通成员被拒。
- **认证**：未登录访问所有受保护接口返回 401/405，非成员访问返回 403/404。

测试使用 Django 测试客户端，通过 `Client` 模拟 HTTP 请求，并预先建立好友关系、创建会话和消息。测试前需执行数据库迁移。

**运行测试**:
```bash
python manage.py test chat