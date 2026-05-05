# `friends` 模块开发文档

本文档详细说明 `friends` 应用模块的设计与实现，涵盖好友关系的全生命周期管理，包括发送请求、审核、分组、删除以及相关的业务逻辑。供开发、测试与维护参考。

## 1. 模块概述

`friends` 模块是即时通讯系统社交关系的核心，负责管理用户之间的好友连接。主要功能包括：

1.  **好友列表**：查看所有已接受的好友，并支持按自定义分组展示。
2.  **好友请求**：发送好友申请、查看收到的待处理请求、查看自己发出的待处理请求。
3.  **处理请求**：接受或拒绝好友请求；接受后自动创建两人之间的私聊会话。
4.  **分组管理**：修改指定好友的分组名称（仅影响自己的视角）。
5.  **删除好友**：解除好友关系，从数据库彻底移除记录。
6.  **好友详情**：查看特定好友的公开资料信息。
7.  **服务层封装**：核心逻辑集中在 `FriendService`，利用数据库事务保证数据一致性，并提供静态工具方法供其他模块复用。

本模块遵循 RESTful API 设计，所有接口返回统一格式的 JSON 数据。

---

## 2. 数据模型 (`models.py`)

- **路径**: `friends/models.py`

核心模型为 `Friendship`，用于记录两个用户之间的社交关系。一条记录即可描述关系，方向由 `from_user`（发起方）和 `to_user`（接收方）区分。

| 字段名            | 类型            | 描述                                                         |
| ----------------- | --------------- | ------------------------------------------------------------ |
| `id`              | `AutoField`     | 主键，自动生成。                                             |
| `from_user`       | `ForeignKey`    | 发起请求的用户，关联 `User` 模型。                           |
| `to_user`         | `ForeignKey`    | 接收请求的用户，关联 `User` 模型。                           |
| `status`          | `CharField`     | 关系状态：`pending`（待处理）、`accepted`（已接受）、`rejected`（已拒绝）。 |
| `from_user_group` | `CharField`     | 发起方对该好友的分组名称，默认 “默认分组”。                  |
| `to_user_group`   | `CharField`     | 接收方对该好友的分组名称，默认 “默认分组”。                  |
| `created_at`      | `DateTimeField` | 记录创建时间，自动设置。                                     |
| `updated_at`      | `DateTimeField` | 最后更新时间，每次保存自动刷新。                             |

**关键设计**:

- **双向唯一性**：通过 `UniqueConstraint` 确保两个用户之间只存在一条 `Friendship` 记录，无论是 `A→B` 还是 `B→A` 都用同一条记录表示。
- **防自添加**：`CheckConstraint` 禁止 `from_user` 与 `to_user` 相同，防止用户添加自己。
- **独立分组**：`from_user_group` 和 `to_user_group` 分别由双方各自维护，互不影响，实现好友列表的自定义分组功能。
- **查询优化**：在 `(from_user, status)` 和 `(to_user, status)` 上建立组合索引，加快好友列表和请求列表的检索速度。
- **管理后台**：`FriendshipAdmin` 配置了列表展示、搜索、筛选、只读字段以及批量操作（标记为已接受/已拒绝），方便后台管理。

---

## 3. 服务层 (`services/friend_service.py`)

- **路径**: `friends/services/friend_service.py`

`FriendService` 是一个纯静态方法类，封装了所有与好友相关的核心业务逻辑，并通过 `@transaction.atomic` 确保在多步骤操作时的数据一致性。该层作为 HTTP 视图与数据模型之间的中间层，也被 `chat` 模块调用以校验好友关系。

### 3.1 发送好友请求 (`send_request`)

处理发送好友请求的复杂逻辑：
- 校验不能向自己发送。
- 检查是否已存在关系记录（任一方向）。
  - 若对方已向自己发送 `pending` 请求，则直接将该请求状态改为 `accepted`，双方立即成为好友。
  - 若已存在 `accepted` 记录，则抛出“已经是好友”错误。
  - 若存在自己发出的 `pending` 请求，则提示“请求已存在”。
  - 若之前存在 `rejected` 记录，则将其状态重置为 `pending`，允许再次申请。
- 若无任何记录，则创建一条新的 `pending` 记录。

### 3.2 接受好友请求 (`accept_request`)

- 仅请求的接收方（`to_user`）可以操作。
- 校验请求状态必须为 `pending`，否则抛出错误。
- 将状态更新为 `accepted`。
- **副作用**：自动检查双方是否已有私聊会话，若无则创建一个 `Conversation(is_group=False)` 并为两人添加参与者记录，确保好友可以立即聊天。

### 3.3 拒绝好友请求 (`reject_request`)

- 仅接收方可操作。
- 校验状态为 `pending` 后将其改为 `rejected`。

### 3.4 获取好友列表 (`get_friends`)

- 查询所有 `accepted` 且与当前用户相关的记录（无论是发起方还是接收方）。
- 返回一个列表，每项包含好友的 `User` 对象以及当前用户视角的分组名称（若当前用户是发起方则取 `from_user_group`，否则取 `to_user_group`）。

### 3.5 修改好友分组 (`change_group_name`)

- 找到双方均为 `accepted` 的记录，根据当前用户在记录中的位置，更新对应的分组字段（`from_user_group` 或 `to_user_group`）。

### 3.6 删除好友 (`delete_friend`)

- 查找 `accepted` 记录，若存在则直接删除整条记录，彻底解除好友关系。

### 3.7 工具方法与查询

- **`are_friends(user1, user2)`**：静态方法，判断任意两个用户是否为好友（状态为 `accepted`）。被 `chat` 模块的会话列表和群创建逻辑频繁调用。
- **`get_received_requests(user)`**：获取当前用户作为接收方且状态为 `pending` 的请求。
- **`get_sent_requests(user)`**：获取当前用户作为发起方且状态为 `pending` 的请求。

---

## 4. API 视图 (`views.py`)

- **路径**: `friends/views.py`

所有视图函数均使用自定义装饰器 `@jwt_required` 进行身份验证，该装饰器从请求头 `Authorization` 中提取 Bearer Token，校验 JWT 后获取用户对象并附加到 `req.user`。若未认证或 Token 无效，返回 401。

### 4.1 `get_friend_list(req)` – 获取好友列表

- **方法**: `GET`
- **端点**: `/api/friends/`
- **功能**: 调用 `FriendService.get_friends` 获取好友数据，构造包含 `user_id`, `username`, `avatar`, `group_name` 的列表返回。头像为空时返回空字符串。

### 4.2 `friend_requests_dispatch(req)` – 请求分发

- **方法**: `GET` / `POST`
- **端点**: `/api/friends/requests/`
- **GET**: 返回当前用户收到的所有 `pending` 好友请求，每项包含 `request_id`, 发送者信息（`user_id`, `username`, `avatar`）及 `created_at`。
- **POST**: 发送好友请求。需要请求体 `{"target_user_id": <int>}`。成功返回 202，失败返回 400 并包含具体错误信息（如“请求已存在”“已经是好友”等）。

### 4.3 `get_sent_requests(req)` – 查看已发送请求

- **方法**: `GET`
- **端点**: `/api/friends/requests/sent/`
- **功能**: 返回当前用户发出且状态为 `pending` 的请求列表，每项包含接收者信息及创建时间。

### 4.4 `accept_friend_request(req, request_id)` – 同意好友请求

- **方法**: `POST`
- **端点**: `/api/friends/requests/<id>/accept/`
- **功能**: 调用服务层方法接受请求。成功后返回 `"Friend accepted"`，自动创建私聊。若请求不存在或状态不正确，返回 400。

### 4.5 `reject_friend_request(req, request_id)` – 拒绝好友请求

- **方法**: `POST`
- **端点**: `/api/friends/requests/<id>/reject/`
- **功能**: 调用服务层方法拒绝请求。成功返回 `"Friend request rejected"`。

### 4.6 `change_friend_group(req, friend_id)` – 修改好友分组

- **方法**: `PUT`
- **端点**: `/api/friends/<friend_id>/group/`
- **请求体**: `{"group_name": "新分组名"}`
- **功能**: 更新当前用户对指定好友的分组名称，失败时返回 400（如非好友关系）。

### 4.7 `delete_friend(req, friend_id)` – 删除好友

- **方法**: `DELETE`
- **端点**: `/api/friends/<friend_id>/`
- **功能**: 调用服务层方法删除好友关系，成功返回 `204 No Content`，若对方不存在或非好友则返回 400。

### 4.8 `info_friend(req, friend_id)` – 好友详情

- **方法**: `GET`
- **端点**: `/api/friends/<friend_id>/info/`
- **功能**: 返回指定好友的公开信息，包括 `user_id`, `username`, `email`, `avatar`, `birthday`, `address`, `signature`。主要用于查看好友的详细资料。

---

## 5. URL 路由 (`urls.py`)

- **路径**: `friends/urls.py`

路由前缀统一为 `/api/friends/`，具体映射如下：

| 完整路径                                   | 视图函数                 | 方法       | 描述                   |
| ------------------------------------------ | ------------------------ | ---------- | ---------------------- |
| `/api/friends/`                            | `get_friend_list`        | GET        | 获取好友列表           |
| `/api/friends/requests/`                   | `friend_requests_dispatch` | GET / POST | 获取收到的请求 / 发送请求 |
| `/api/friends/requests/sent/`              | `get_sent_requests`      | GET        | 查看已发送请求         |
| `/api/friends/requests/<id>/accept/`       | `accept_friend_request`  | POST       | 同意好友请求           |
| `/api/friends/requests/<id>/reject/`       | `reject_friend_request`  | POST       | 拒绝好友请求           |
| `/api/friends/<friend_id>/group/`          | `change_friend_group`    | PUT        | 修改好友分组           |
| `/api/friends/<friend_id>/`                | `delete_friend`          | DELETE     | 删除好友               |
| `/api/friends/<friend_id>/info/`           | `info_friend`            | GET        | 好友详细信息           |

所有端点都需要有效的 JWT 认证。

---

## 6. 单元测试 (`tests.py`)

- **路径**: `friends/tests.py`
- **测试类**: `FriendsAPITestCase(TestCase)`

提供了 **20+** 个测试用例，覆盖所有 HTTP 接口以及服务层的关键逻辑。测试使用 Django 测试客户端，预创建多个用户并获取 JWT，模拟真实请求。

**主要测试覆盖范围**：

- **好友列表**
  - 空列表场景：新用户无好友时返回空数组。
  - 有好友场景：验证返回结构包含 `user_id`、`username`、`avatar`、`group_name`；验证双方各自看到的分组名称不同。
  - 双向性：确认好友关系是双向的，双方都能看到对方。

- **发送好友请求**
  - 成功发送返回 202，数据库中出现 `pending` 记录。
  - 自我添加返回 400。
  - 重复发送返回 400，提示“请求已存在”。
  - 已是好友再次发送返回 400，提示“已经是好友”。
  - 被拒绝后重新发送：验证原 `rejected` 记录变为 `pending`。

- **查看收到的请求**
  - 存在请求时返回正确的 `request_id` 和发送者信息。
  - 无请求时返回空列表。

- **同意好友请求**
  - 接受后状态变为 `accepted`，自动创建私聊会话（验证 `Conversation` 记录存在）。
  - 重复接受已处理请求返回错误（状态不是 `pending`）。
  - 请求 ID 不存在返回错误。
  - 非接收者操作返回错误。

- **拒绝好友请求**
  - 拒绝后状态变为 `rejected`。
  - 拒绝不存在的请求返回错误。

- **修改好友分组**
  - 修改成功且数据库字段更新。
  - 对非好友操作返回错误。

- **删除好友**
  - 删除成功后返回 204，数据库中记录消失。
  - 删除非好友返回错误。

- **权限与认证**
  - 所有端点在没有提供 Token 的情况下返回 401 或 405。

- **额外验证**
  - 自动私聊创建：通过服务层和 API 均验证接受好友后会话的创建，且重复接受不会创建重复会话。
  - 边界场景：覆盖好友关系的多样性，确保业务规则健壮。

测试前需要执行数据库迁移，运行命令：
```bash
python manage.py test friends
```