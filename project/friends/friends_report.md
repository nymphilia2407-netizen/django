# friends 模块开发文档

本文档对即时通讯系统中 `friends`（好友）模块进行全面说明，涵盖需求分析、工作流程、模块与 API 设计以及数据库结构，帮助开发、测试与维护人员快速掌握该模块的设计与实现。

---

## 1. 需求分析

### 1.1 用户故事

| 编号 | 角色 | 用户故事 | 验收条件 |
|------|------|----------|----------|
| US1 | 用户 | 作为用户，我可以查看自己的好友列表，并看到好友所属的分组。 | 调用好友列表接口，返回已接受的好友，包含用户信息及我设置的分组名称。 |
| US2 | 用户 | 作为用户，我可以向其他用户发送好友请求。 | 给定目标用户 ID，发送请求后，对方能收到一条待处理请求；若已存在记录则按规则处理（直接成为好友、提示重复、恢复已拒绝请求等）。 |
| US3 | 用户 | 作为用户，我可以查看自己收到的待处理好友请求。 | 请求列表接口返回所有状态为 pending 且接收者是我的记录，包含发送者信息。 |
| US4 | 用户 | 作为用户，我可以查看自己发出的待处理好友请求。 | 发出的请求接口返回我发起且状态为 pending 的记录，包含接收者信息。 |
| US5 | 用户 | 作为用户，我可以同意好友请求，同意后双方成为好友并自动建立私聊会话。 | 同意请求后，关系状态变为 accepted，系统检查并创建一个私聊会话（若不存在），在聊天模块中可见。 |
| US6 | 用户 | 作为用户，我可以拒绝好友请求。 | 拒绝后，关系状态变为 rejected，对方可以再次发送请求。 |
| US7 | 用户 | 作为用户，我可以修改某个好友的分组名称（仅影响自己视角）。 | 调用修改分组接口，更新我在 Friendship 记录中对应的分组字段，不影响对方的分组。 |
| US8 | 用户 | 作为用户，我可以删除好友，彻底解除好友关系。 | 删除后，Friendship 记录被移除，双方不再互为好友，与此关联的聊天功能以各自历史对话为准。 |
| US9 | 用户 | 作为用户，我可以查看特定好友的公开资料信息。 | 通过好友详情接口返回指定用户的 username、email、avatar、birthday、address、signature 等信息。 |
| US10 | 管理员 | 作为后台管理员，可以在 Django Admin 中查看、筛选、搜索好友关系，并且可以批量标记请求为已接受或已拒绝，但不能新增、修改或删除记录（超级管理员可删除/修改）。 | 后台列表显示 ID、关系描述、发起者、接收者、状态、是否好友等列；支持搜索用户名、按状态/创建时间筛选；普通管理员无新增、修改、删除权限。 |

### 1.2 用例图

```mermaid
flowchart LR

    %% ===== 参与者 =====
    User([普通用户])
    Admin([后台管理员])

    %% ===== 用例 =====
    UC1((查看好友列表))
    UC2((发送好友请求))
    UC3((查看收到的请求))
    UC4((查看发出的请求))
    UC5((同意好友请求))
    UC6((拒绝好友请求))
    UC7((修改好友分组))
    UC8((删除好友))
    UC9((查看好友详情))
    UC10((后台查看/筛选/批量操作))
    UC11((自动创建私聊会话))

    %% ===== 普通用户关联 =====
    User --> UC1
    User --> UC2
    User --> UC3
    User --> UC4
    User --> UC5
    User --> UC6
    User --> UC7
    User --> UC8
    User --> UC9

    %% ===== 管理员关联 =====
    Admin --> UC10

    %% ===== 扩展逻辑 =====
    UC5 -.include.-> UC11
```

### 1.3 好友请求生命周期泳道图

#### 场景一：正常发送请求并同意

```mermaid
sequenceDiagram

    actor A as 用户A
    participant S as Friends系统
    actor B as 用户B

    A->>S: 发送好友请求(B)

    activate S

    S->>S: 参数校验
    S->>S: 检查历史关系记录

    alt 无历史记录
        S->>S: 创建 pending 请求
        S-->>A: 返回 202
    end

    deactivate S

    B->>S: 查看收到的请求

    activate S
    S-->>B: 返回请求列表
    deactivate S

    B->>S: 同意好友请求

    activate S

    S->>S: 校验请求状态
    S->>S: 更新状态为 accepted

    alt 不存在私聊会话
        S->>S: 创建 Conversation(is_group=False)
        S->>S: 添加双方参与者
    end

    S-->>B: 返回成功信息

    deactivate S

    Note over A,B: 双方好友列表均显示对方
```

---

#### 场景二：双向 pending 请求自动通过

```mermaid
sequenceDiagram

    actor A as 用户A
    participant S as Friends系统
    actor B as 用户B

    Note over B,S: 已存在 B→A 的 pending 请求

    A->>S: 发送好友请求(B)

    activate S

    S->>S: 检测到反向 pending 请求
    S->>S: 自动更新为 accepted

    S->>S: 创建私聊会话
    S->>S: 添加双方参与者

    S-->>A: 返回 202

    deactivate S

    Note over A,B: 双方立即成为好友
```

---

#### 场景三：拒绝后重新发送

```mermaid
sequenceDiagram

    actor A as 用户A
    participant S as Friends系统
    actor B as 用户B

    Note over S: 已存在 rejected 状态记录

    A->>S: 再次发送好友请求(B)

    activate S

    S->>S: 将 rejected 重置为 pending

    S-->>A: 返回 202

    deactivate S
```

---

#### 场景四：重复发送或已为好友

```mermaid
sequenceDiagram

    actor A as 用户A
    participant S as Friends系统

    A->>S: 重复发送好友请求

    activate S

    alt 已存在 pending 请求
        S-->>A: 400 请求已存在

    else 已为 accepted 状态
        S-->>A: 400 已经是好友
    end

    deactivate S
```

### 1.4 状态机

```mermaid
stateDiagram-v2
    direction LR

    [*] --> pending : 创建好友请求

    pending --> accepted : 同意
    pending --> rejected : 拒绝

    rejected --> pending : 重新发送请求

    accepted --> [*] : 删除好友

    note right of pending
        若存在反向 pending 请求：
        可直接自动 accepted
    end note
```

状态转换约束：

- `pending → accepted`
  - 仅接收方（to_user）允许执行。

- `pending → rejected`
  - 仅接收方允许执行。

- `rejected → pending`
  - 仅原始发送方（from_user）允许执行。

特殊逻辑：

- 若系统检测到：
  - 已存在 `B → A` 的 `pending` 请求；
  - 此时 A 再向 B 发送请求；
- 则系统直接将原记录更新为 `accepted`；
- 双方立即成为好友；
- 并自动创建私聊会话（若不存在）。

---

## 2. 模块与 API 文档

### 2.1 模块划分

`friends` 模块采用典型 Django 应用结构，各个文件职责如下：

| 文件 / 类 | 用途 |
|-----------|------|
| `models.py` | 定义核心数据模型 `Friendship`，包括字段、约束、索引，以及 `__str__` 方法。 |
| `services/friend_service.py` | 业务逻辑层，`FriendService` 类封装所有好友相关操作（发送请求、接受、拒绝、删除、分组、查询等），使用数据库事务保证一致性，并为其他模块提供 `are_friends` 等静态工具方法。 |
| `views.py` | HTTP 视图层，通过装饰器实现 JWT 认证，接收请求并调用服务层方法，返回统一格式的 JSON 响应。所有视图均支持正确的 HTTP 方法，并对异常进行捕获。 |
| `urls.py` | URL 路由配置，将 API 端点映射到相应视图函数。 |
| `admin.py` | Django Admin 后台管理配置，`FriendshipAdmin` 定制列表展示、过滤器、搜索、只读字段、权限控制以及批量操作（标记为已接受/已拒绝）。 |
| `apps.py` | Django 应用配置类 `FriendsConfig`。 |
| `tests.py` | 单元测试，覆盖所有 API 端点、服务层逻辑、边界场景和权限验证，确保模块功能正确性。 |

### 2.2 API 交互规范

- 所有接口返回格式统一为 JSON，结构为：
  - 成功：`{"code": 0, "info": "Succeed", "data": ... }` 或仅 `{"code": 0, "info": "..."}`，部分接口 204 无内容。
  - 失败：`{"code": 非 0 整数, "info": "错误描述"}`，HTTP 状态码按照前后端交流达成的共识确定。
- 身份验证：除登录接口外，所有 `/api/friends/` 下的端点都需要在请求头 `Authorization` 中携带 Bearer JWT Token，由 `jwt_required` 装饰器处理，无效或缺失返回 401。
- 请求体格式：对于 POST 和 PUT，使用 JSON 格式，`Content-Type: application/json`。

### 2.3 API 详细说明

#### 2.3.1 获取好友列表

- **端点**：`GET /api/friends/`
- **功能**：返回当前用户的所有已接受好友，包含好友 ID、用户名、头像 URL（若未设置则为空字符串）以及当前用户对该好友的分组名称。
- **请求**：无请求体。
- **成功响应**：200 OK
  - body 示例：
    ```
    {
      "code": 0,
      "data": [
        {
          "user_id": 2,
          "username": "friend1",
          "avatar": "",
          "group_name": "默认分组"
        }
      ]
    }
    ```
- **错误**：401 未认证。

#### 2.3.2 发送好友请求 / 查看收到的请求

- **端点**：`POST /api/friends/requests/`（发送） / `GET /api/friends/requests/`（查看收到的请求）
- **发送请求（POST）**：
  - 请求体：
    {
      "target_user_id": 整数
    }
  - 成功响应：202 Accepted
    {
      "code": 0,
      "info": "Friend request sent"
    }
  - 错误响应（400）：
    - 目标用户不存在：`{"code": -2, "info": "User not found"}`
    - 不能添加自己：`{"code": -2, "info": "不能添加自己为好友"}`
    - 请求已存在：`{"code": -2, "info": "请求已存在"}`
    - 已经是好友：`{"code": -2, "info": "已经是好友"}`
- **查看收到的请求（GET）**：
  - 无请求体。
  - 成功响应：200 OK
    {
      "code": 0,
      "data": [
        {
          "request_id": 1,
          "from_user": {
            "user_id": 3,
            "username": "sender",
            "avatar": "",
            "email": "sender@example.com",
            "birthday": null,
            "address": null,
            "signature": null
          },
          "created_at": "2026-05-13T10:00:00"
        }
      ]
    }
  - 空列表时 `data` 为 `[]`。

#### 2.3.3 查看已发送的好友请求

- **端点**：`GET /api/friends/requests/sent/`
- **功能**：返回当前用户发出的、状态为 `pending` 的请求列表，包含接收者信息及创建时间。
- **成功响应**：200 OK，格式与收到的请求类似，但用户信息放在 `to_user` 字段中。
  ```json
  {
    "code": 0,
    "data": [
      {
        "request_id": 2,
        "to_user": {
          "user_id": 4,
          "username": "receiver",
          "avatar": "",
          "email": "receiver@example.com",
          "birthday": null,
          "address": null,
          "signature": null
        },
        "created_at": "2026-05-13T11:00:00"
      }
    ]
  }
  ```

#### 2.3.4 同意好友请求

- **端点**：`POST /api/friends/requests/{request_id}/accept/`
- **功能**：接收方（to_user）同意指定 ID 的好友请求，成功后关系变为 `accepted`，并自动创建私聊会话（若不存在）。
- **请求体**：空 JSON 对象 `{}`。
- **成功响应**：200 OK
  ```json
  {
    "code": 0,
    "info": "Friend accepted"
  }
  ```
- **错误**：
  - 400：请求不存在（`请求不存在`）、请求状态不是 pending（`请求状态错误`）、当前用户非接收者（视为请求不存在）。

#### 2.3.5 拒绝好友请求

- **端点**：`POST /api/friends/requests/{request_id}/reject/`
- **功能**：接收方拒绝待处理请求，状态变为 `rejected`。
- **请求体**：空 JSON 对象 `{}`。
- **成功响应**：200 OK
  ```json
  {
    "code": 0,
    "info": "Friend request rejected"
  }
  ```
- **错误**：
  - 400：请求不存在或状态错误。

#### 2.3.6 修改好友分组

- **端点**：`PUT /api/friends/{friend_id}/group/`
- **功能**：更新当前用户对指定好友的分组名称（仅修改自己的分组字段）。
- **请求体**：
  ```json
  {
    "group_name": "新分组名"
  }
  ```
- **成功响应**：200 OK
  ```json
  {
    "code": 0,
    "info": "Succeed"
  }
  ```
- **错误**：
  - 400：好友关系不存在（`好友关系不存在`）、`friend_id` 对应的用户不是好友。

#### 2.3.7 删除好友

- **端点**：`DELETE /api/friends/{friend_id}/`
- **功能**：删除当前用户与指定用户之间的好友关系（只要存在 accepted 记录），彻底移除 `Friendship` 记录。
- **成功响应**：204 No Content（无响应体）。
- **错误**：
  - 400：用户不存在（`User not found`）或好友关系不存在（`好友关系不存在`）。

#### 2.3.8 好友详细信息

- **端点**：`GET /api/friends/{friend_id}/info/`
- **功能**：查看指定好友的公开资料信息，无需验证好友关系（只需用户存在）。
- **成功响应**：200 OK
  ```json
  {
    "code": 0,
    "data": {
      "user_id": 2,
      "username": "friend1",
      "email": "friend1@test.com",
      "avatar": "/media/avatars/avatar1.png",
      "birthday": "1995-08-20",
      "address": "北京",
      "signature": "签名内容"
    }
  }
  ```
- **错误**：
  - 400：用户不存在（`User not found`）。

#### 2.3.9 获取好友分组列表

- **端点**：`GET /api/friends/groups/`
- **功能**：返回当前用户所有已接受好友的分组名称（去重，排序）。
- **成功响应**：200 OK
  ```json
  {
    "code": 0,
    "data": ["同事", "同学", "默认分组"]
  }
  ```

### 2.4 认证与通用错误

| 状态码 | 含义 |
|--------|------|
| 401 | 未携带 Authorization 头，或 JWT 无效/过期 |
| 403 | JWT 中的用户 ID 在数据库中不存在 |
| 405 | 请求方法不允许（接口只接受特定的 HTTP 动词） |
| 400 | 业务逻辑错误（如数据校验失败、不存在等） |
| 202 | 好友请求发送成功 |
| 200 | 操作成功 |
| 204 | 操作成功（删除）且无响应体 |

---

## 3. 数据库设计文档

### 3.1 核心数据模型

模块仅包含一个核心模型 `Friendship`，用于记录用户之间的关系。其设计理念是：一条记录代表两个用户之间的唯一关系，方向由 `from_user`（发起方）和 `to_user`（接收方）区分，独立分组字段允许双方各自维护分组名称。

### 3.2 Friendship 表结构

| 字段名 | 类型 | 约束 | 描述 |
|--------|------|------|------|
| `id` | `AutoField` | 主键，自动生成 | 记录唯一标识 |
| `from_user` | `ForeignKey(User)` | `on_delete=CASCADE`，`related_name='sent_requests'` | 发起请求的用户 |
| `to_user` | `ForeignKey(User)` | `on_delete=CASCADE`，`related_name='received_requests'` | 接收请求的用户 |
| `status` | `CharField(max_length=10)` | 可选值：`pending`、`accepted`、`rejected`；默认 `pending` | 好友请求的状态 |
| `from_user_group` | `CharField(max_length=50)` | 默认 "默认分组" | 发起方对该好友的分组名称 |
| `to_user_group` | `CharField(max_length=50)` | 默认 "默认分组" | 接收方对该好友的分组名称 |
| `created_at` | `DateTimeField` | `auto_now_add=True` | 记录创建时间 |
| `updated_at` | `DateTimeField` | `auto_now=True` | 最后更新时间 |

### 3.3 约束与索引

- **CheckConstraint**：
  - 名称：`prevent_self_friendship`
  - 条件：`~Q(from_user=F('to_user'))`
  - 作用：禁止用户添加自己为好友。
- **UniqueConstraint**：
  - 名称：`unique_friendship_pair`
  - 字段：`('from_user', 'to_user')`
  - 作用：保证两个用户之间最多只有一条记录，无论方向如何（业务层通过查询时同时检查正向和反向来确保唯一性，但数据库唯一约束仅针对 (from_user, to_user) 的组合；由于业务逻辑在创建时总是以 from_user=发起方、to_user=接收方 且检查双向已存在记录，因此不会出现重复）。
- **索引**：
  - `Index(fields=['from_user', 'status'])`：加速“我发送的请求”及“好友列表（作为发起方）”的查询。
  - `Index(fields=['to_user', 'status'])`：加速“我收到的请求”及“好友列表（作为接收方）”的查询。

### 3.4 表间关系

`Friendship` 通过两个外键关联到用户模型（`settings.AUTH_USER_MODEL`）：
- `from_user` 和 `to_user` 均指向同一 User 表，形成同一张表内的多对一关系。
- 通过 `related_name` 可以方便地从用户对象反向查询：
  - `user.sent_requests.all()` 获取该用户作为发起方的所有 Friendship。
  - `user.received_requests.all()` 获取该用户作为接收方的所有 Friendship。
- 与 `chat` 模块的 `Conversation` 和 `ConversationParticipant` 没有直接的数据库外键约束，但在业务层通过服务方法（如接受好友请求时创建私聊会话）进行关联。

### 3.5 管理后台配置

`FriendshipAdmin` 在 Django Admin 中注册了该模型，并提供以下定制：
- **列表显示**：`id`, `relation`（自定义展示 `from_user → to_user`）, `from_user`, `to_user`, `status`, `is_friend`（布尔字段，表示是否为 accepted）, `created_at`, `updated_at`。
- **查询优化**：使用 `list_select_related` 预加载关联用户。
- **搜索**：支持按 `from_user__username` 和 `to_user__username` 搜索。
- **过滤**：可按 `status` 和 `created_at` 筛选。
- **排序**：默认按 `created_at` 降序。
- **分页**：每页 20 条。
- **只读字段**：`from_user`, `to_user`, `created_at`, `updated_at` 不可编辑。
- **权限**：普通管理员只能查看（`has_add_permission` 返回 False），`has_change_permission` 和 `has_delete_permission` 仅超级用户可用。
- **数据校验**：重写 `save_model`，禁止添加自己为好友。
- **批量操作**：提供 `mark_as_accepted`（将 selected 中状态为 pending 的请求改为 accepted）和 `mark_as_rejected` 两个 action。

---

## 4. 部署与测试

- **运行环境**：Django 项目，依赖自定义 JWT 工具、`utils` 包。
- **测试命令**：`python manage.py test friends`
- **测试覆盖**：包含 20+ 用例，涵盖所有 API 端点、服务层逻辑、权限、数据库约束以及自动私聊创建等关键业务场景。
- **数据库迁移**：`python manage.py makemigrations` 和 `python manage.py migrate` 会自动创建 `Friendship` 表及约束。

此文档基于当前代码版本生成，后续如有新增接口或模型变更，应同步更新本说明文档。