# 即时通信系统 · 后端

基于 **Django 4.2**、**Django Channels** 与 **Daphne** 的即时通信 API 服务：用户认证、好友、单聊/群聊、消息加密存储、WebSocket 实时推送与群同步事件。

## 技术栈

| 类别 | 说明 |
|------|------|
| 框架 | Django 4.2、Django REST 风格 JSON 视图 |
| 实时 | Django Channels 4、Daphne ASGI |
| 认证 | JWT（`Authorization: Bearer <token>`） |
| 数据库 | 本地默认 SQLite；生产推荐 PostgreSQL |
| 广播 / 缓存 | 本地默认内存 Channel Layer + LocMem；生产推荐 Redis |
| 消息体 | 正文 AES 加密存储；检索使用 `content_search` 明文索引字段 |

依赖见 `requirements.txt`。

## 环境变量

复制 `.env.example` 为 `.env`，或在部署平台配置同名变量。本地开发**可不设置**，将使用 SQLite + 内存 Channel Layer + LocMem 缓存。

| 变量 | 说明 |
|------|------|
| `DATABASE_URL` | PostgreSQL 连接串，如 `postgres://user:pass@host:5432/chatdb` |
| `POSTGRES_*` | 未解析 URL 时的分项配置（`DB` / `USER` / `PASSWORD` / `HOST` / `PORT`） |
| `REDIS_URL` | Redis 地址；启用 Redis Channel Layer 与 Django 缓存 |
| `REDIS_CACHE_DB` | 缓存库编号，默认 `1` |
| `DJANGO_DEBUG` | 设为 `True` 开启 DEBUG |
| `DJANGO_ALLOWED_HOSTS` | 逗号分隔的主机名 |
| `ENCRYPTION_KEY` | 消息加密密钥（生产务必更换） |

## 本地开发

```bash
cd django/project

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt

python manage.py migrate
python manage.py runserver 0.0.0.0:80
# 或使用 ASGI（WebSocket 必需）：
# daphne -b 0.0.0.0 -p 80 bigHW.asgi:application
```

健康检查：`GET /` 或 `GET /health/` 返回 `OK`。

前端默认 API 地址为 `http://127.0.0.1:80`，与 `front-end` 中 `VITE_API_BASE_URL` 一致。

## API 概览

所有业务接口前缀为 `/api/`，响应体统一 `{ "code": 0, "data": ... }`（失败时 `code != 0`）。

| 前缀 | 模块 | 主要能力 |
|------|------|----------|
| `/api/auth/` | 用户认证 | 注册、登录、登出 |
| `/api/users/` | 用户资料 | 当前用户 CRUD、用户搜索 |
| `/api/friends/` | 好友 | 好友列表、分组、请求收发与处理 |
| `/api/conversations/` | 会话与消息 | 会话列表、历史消息、搜索、@ 提醒、删消息 |
| `/api/groups/` | 群聊 | 建群、成员、禁言、公告、邀请 |
| `/api/user/` | 用户侧群邀请 | 待处理邀请、接受/拒绝 |

### 历史消息（游标分页）

`GET /api/conversations/<conv_id>/messages/` 默认使用游标分页，避免 `COUNT(*)`：

| 参数 | 说明 |
|------|------|
| `page_size` | 每页条数 |
| `before_message_id` | 拉取该 ID 之前的更早消息 |

响应额外字段：`has_more`、`oldest_message_id`。兼容旧客户端：`page>1` 且未传 `before_message_id` 时仍走 Paginator。

### 消息搜索

`GET /api/conversations/messages/search/?q=关键词` 使用 `Message.content_search` 索引字段，无需逐条解密。

## WebSocket

| 路径 | Consumer | 用途 |
|------|----------|------|
| `ws/chat/` | `ChatConsumer` | 发消息、已读回执、群同步、`subscribe_room` / `unsubscribe_room` |
| `ws/friend-notifications/` | `FriendNotificationConsumer` | 好友请求等用户级通知 |

连接时在 URL 查询参数或握手头中携带 JWT（见 `chat/middleware.py`）。

**订阅模型：**

- 连接成功后仅加入 `user_{id}` 组（用户级推送）。
- 客户端对每个会话发送 `{ "type": "subscribe_room", "data": { "conversation_id": N } }` 后，才加入 `room_{N}` 并接收该会话的 `new_message`。
- 前端在会话列表加载后为**全部会话**补订，保证非当前会话也能即时推送。

## 项目结构

```
django/project/
├── manage.py
├── bigHW/              # 项目配置：settings、urls、asgi
├── users/              # 用户模型、注册登录、资料
├── friends/            # 好友关系、请求、分组
├── chat/               # 会话、消息、WebSocket、群相关视图
├── groups/             # 群模型（与 chat 协作）
├── utils/              # 加密、JWT 用户缓存等
└── requirements.txt
```

## 性能与实现要点

- **会话列表**（`conversation_list`）：批量查询成员、未读数与最后一条消息，避免 N+1。
- **数据库索引**：`ConversationParticipant`、`Message`、`MessageDeletion`、`OfflineMention` 等热字段（迁移 `0010_add_performance_indexes`）。
- **JWT 用户缓存**（`utils/jwt_user.py`）：60s TTL，减少每个 HTTP/WS 请求的 User 查询；生产配置 `REDIS_URL` 后跨进程共享。
- **消息搜索**：新建消息时同步写入 `content_search`（迁移 `0011_message_content_search`）；历史数据迁移脚本已包含 backfill。
- **WebSocket 连接**：不在 `connect` 时订阅全部 room，由客户端 lazy `subscribe_room`，缩短首连耗时。

## 生产部署建议

1. 设置 `DATABASE_URL`（PostgreSQL）与 `REDIS_URL`。
2. 使用 Daphne / uvicorn 等 ASGI 服务器，并配置多 worker 时**必须**使用 Redis Channel Layer。
3. 关闭 `DEBUG`，配置 `DJANGO_ALLOWED_HOSTS` 与强 `SECRET_KEY` / `ENCRYPTION_KEY`。
4. 按需收紧 `bigHW/settings.py` 中的 CORS 白名单。
