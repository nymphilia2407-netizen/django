# users 模块开发文档

本文档详细说明 `users` 应用模块的设计与实现，涵盖用户账户的注册、登录、登出、个人信息管理与搜索等功能。供开发、测试与维护参考。

## 1. 需求分析

### 1.1 用户故事

| 编号 | 角色 | 用户故事 | 验收条件 |
|------|------|----------|----------|
| US1 | 游客 | 作为新用户，我可以注册账户，提供用户名、邮箱和密码，并可选择上传头像。 | 注册接口返回 201，数据库新增用户且密码加密存储；用户名或邮箱重复则拒绝并提示错误。 |
| US2 | 用户 | 我可以使用邮箱和密码登录系统，获取访问令牌。 | 登录成功返回 JWT token 及基本信息，凭证错误返回 401 并提示无效凭证。 |
| US3 | 用户 | 我可以登出系统，使当前令牌失效（由客户端清除）。 | 登出接口校验令牌，成功返回 200 并提示成功。 |
| US4 | 用户 | 我可以查看自己的个人资料，包括用户名、邮箱、头像、生日、住址、签名。 | GET 个人信息接口返回完整资料。 |
| US5 | 用户 | 我可以修改自己的个人资料（用户名、邮箱、头像、生日、住址、签名）及密码，修改密码或邮箱时需提供当前密码验证。 | 修改成功后数据库更新，错误密码拒绝修改。 |
| US6 | 用户 | 我可以注销自己的账户，彻底删除个人数据。 | DELETE 请求返回 204，数据库中用户被移除。 |
| US7 | 用户 | 我可以根据用户名关键词或邮箱搜索其他用户，系统自动排除自己及已有好友。 | 搜索结果不包含当前用户和已有好友，按条件过滤并最多返回 50 条。 |

### 1.2 用例图（文字描述）

```mermaid
flowchart LR

    %% ===== 参与者 =====
    Guest([游客])
    User([注册用户])
    Auth([认证系统 JWT])
    FriendService([好友系统])

    %% ===== 用例 =====
    UC1((注册))
    UC2((登录))
    UC3((登出))
    UC4((查看个人信息))
    UC5((修改个人信息))
    UC6((注销账户))
    UC7((搜索用户))

    %% ===== 游客 =====
    Guest --> UC1
    Guest --> UC2

    %% ===== 注册用户 =====
    User --> UC3
    User --> UC4
    User --> UC5
    User --> UC6
    User --> UC7

    %% ===== JWT 认证 =====
    Auth -.验证 JWT.-> UC3
    Auth -.验证 JWT.-> UC4
    Auth -.验证 JWT.-> UC5
    Auth -.验证 JWT.-> UC6
    Auth -.验证 JWT.-> UC7

    %% ===== 搜索用户依赖 =====
    UC7 -.获取好友列表.-> FriendService
```

#### 注册流程

```mermaid
flowchart LR

subgraph Client["客户端"]
    A1["POST /api/auth/register/"]
    A2["提交 username / email / password / avatar"]
end

subgraph Server["服务端"]
    B1["校验参数完整性"]
    B2{"username 已存在?"}
    B3["返回 1001"]
    B4{"email 已存在?"}
    B5["返回 1002"]
    B6{"头像长度 > 6MB?"}
    B7["返回参数错误"]
    B8["make_password 哈希密码"]
    B9["创建 User"]
    B10["返回 201 Created"]
end

A1 --> A2
A2 --> B1
B1 --> B2

B2 -- 是 --> B3
B2 -- 否 --> B4

B4 -- 是 --> B5
B4 -- 否 --> B6

B6 -- 是 --> B7
B6 -- 否 --> B8

B8 --> B9
B9 --> B10
```

### 1.3 核心流程泳道图

#### 注册流程

```mermaid
sequenceDiagram

    actor C as 客户端
    participant S as 服务端

    C->>S: POST /api/auth/register/
    C->>S: username / email / password / avatar

    activate S

    S->>S: 校验参数完整性

    alt username 已存在
        S-->>C: 1001 用户名已存在

    else email 已存在
        S-->>C: 1002 邮箱已存在

    else avatar 超过 6MB
        S-->>C: 参数错误

    else 校验通过
        S->>S: make_password 哈希密码
        S->>S: 创建 User
        S-->>C: 201 Created
    end

    deactivate S
```

---

#### 登录流程

```mermaid
sequenceDiagram

    actor C as 客户端
    participant S as 服务端

    C->>S: POST /api/auth/login/
    C->>S: email / password

    activate S

    S->>S: 查询 User(email)

    alt 用户不存在或密码错误
        S-->>C: 1003 / 401

    else 登录成功
        S->>S: 生成 JWT
        S-->>C: token / user_id / username / avatar
    end

    deactivate S
```

---

#### 个人信息修改流程

```mermaid
sequenceDiagram

    actor C as 客户端
    participant A as JWT认证系统
    participant S as 服务端

    C->>A: 携带 JWT 请求

    activate A

    A->>A: 验证 JWT
    A-->>S: 返回 current_user

    deactivate A

    C->>S: PUT /api/users/me/

    activate S

    alt 修改密码
        S->>S: 校验 old_password

        alt 旧密码错误
            S-->>C: 1004
        else 校验通过
            S->>S: 更新密码哈希
        end
    end

    alt 修改 email
        S->>S: 校验邮箱唯一性
    end

    alt 修改 username
        S->>S: 校验用户名唯一性
    end

    alt 修改 avatar
        S->>S: 校验头像长度 ≤ 6MB
    end

    S->>S: 保存用户信息

    S-->>C: 返回成功

    deactivate S
```

---

#### 搜索用户流程

```mermaid
sequenceDiagram

    actor C as 客户端
    participant A as JWT认证系统
    participant U as Users系统
    participant F as FriendService

    C->>A: 携带 JWT 请求

    activate A

    A->>A: 验证 JWT
    A-->>U: 返回 current_user

    deactivate A

    C->>U: GET /api/users/search/

    activate U

    alt 提供 email 参数
        U->>U: 精确匹配邮箱
    else 提供 q 参数
        U->>U: 模糊匹配用户名
    end

    U->>F: get_friends(current_user)

    activate F

    F-->>U: 返回好友 ID 列表

    deactivate F

    U->>U: 排除 current_user
    U->>U: 排除好友 ID
    U->>U: username 排序
    U->>U: 限制前 50 条

    U-->>C: 返回用户列表

    deactivate U
```

### 1.4 用户状态机

用户账户生命周期简单，有 `is_active` 字段（默认 `True`）。注册后即为活跃状态；注销后记录删除，状态不可逆。无其它状态（当前版本）。

---

## 2. 模块与 API 文档

### 2.1 模块划分

`users` 应用包含以下核心文件：

| 文件 / 类 | 用途 |
|-----------|------|
| `models.py` | 定义自定义用户模型 `User`，继承 `AbstractUser`，扩展邮箱唯一性、头像、生日、地址、签名等字段。 |
| `views.py` | 实现所有 API 视图函数：`register`、`login`、`logout`、`user_profile`（GET/PUT/DELETE）、`search_users`。使用 JWT 令牌校验和工具函数。 |
| `urls.py` | 路由配置，分为 `urlpatterns_auth`（挂载在 `/api/auth/`）和 `urlpatterns_users`（挂载在 `/api/users/`）。 |
| `tests.py` | 单元测试 `UserAuthAPITestCase`，覆盖 9 个测试用例，验证注册、登录、登出、信息获取/修改、注销、搜索等功能。 |
| `admin.py` | 预留管理后台注册，当前未自定义。 |
| `apps.py` | 应用配置类 `UsersConfig`，指定 `default_auto_field` 和名称。 |

工具依赖：
- `utils.utils_request`：`BAD_METHOD`, `request_failed`, `request_success`。
- `utils.utils_jwt`：`generate_jwt_token`, `check_jwt_token`。
- `utils.utils_require`：`CheckRequire` 装饰器，`require` 参数提取函数。
- `friends.services.friend_service`：在搜索用户时调用 `FriendService.get_friends` 获取好友列表。

### 2.2 API 交互规范

- 所有接口返回 JSON 格式：
  - 成功：`{"code": 0, "info": "Succeed"|"User created successfully"|"Profile updated", "data": {...}}`，注册返回状态码 201，登录返回 200，登出返回 200，信息获取返回 200，信息修改返回 200，注销返回 204。
  - 失败：`{"code": <非0整数>, "info": "错误描述"}`，状态码通常为 400、401、403 等。
- 身份验证：除 `register` 和 `login` 外，所有接口需在请求头携带 `Authorization: Bearer <token>`，由 `check_jwt_token` 验证。
- 请求体格式：对于 POST、PUT，使用 JSON (`Content-Type: application/json`)。

### 2.3 API 详细说明

#### 2.3.1 用户注册

- **端点**：`POST /api/auth/register/`
- **功能**：创建新用户，密码哈希存储，头像可选。
- **请求体**：
  {
    "username": "string (必填)",
    "password": "string (必填)",
    "email": "string (必填，唯一)",
    "avatar": "string (可选，Base64或URL，长度不超过6MB)"
  }
- **成功响应**：201 Created
  {
    "code": 0,
    "info": "User created successfully"
  }
- **错误响应**：
  - 400：`{"code": 1001, "info": "Username already exists"}`（用户名重复）
  - 400：`{"code": 1002, "info": "Email has been registered"}`（邮箱已注册）
  - 400：`{"code": -2, "info": "Invalid avatar"}` 或 `"Avatar data too large"`

#### 2.3.2 用户登录

- **端点**：`POST /api/auth/login/`
- **功能**：验证邮箱和密码，返回 JWT。
- **请求体**：
  {
    "email": "string (必填)",
    "password": "string (必填)"
  }
- **成功响应**：200 OK
  {
    "code": 0,
    "data": {
      "token": "jwt_string",
      "user_id": 1,
      "username": "alice",
      "avatar": "https://..." 
    }
  }
- **错误响应**：
  - 401：`{"code": 1003, "info": "Invalid credentials"}`

#### 2.3.3 用户登出

- **端点**：`POST /api/auth/logout/`
- **鉴权**：需携带 Bearer token。
- **请求体**：无。
- **成功响应**：200 OK
  {
    "code": 0,
    "info": "Succeed"
  }
- **错误响应**：
  - 401：`{"code": 2, "info": "Invalid or expired JWT"}`

#### 2.3.4 获取当前用户信息

- **端点**：`GET /api/users/me/`
- **鉴权**：Bearer token。
- **成功响应**：200 OK
  {
    "code": 0,
    "data": {
      "user_id": 1,
      "username": "alice",
      "email": "alice@example.com",
      "avatar": "...",
      "birthday": "1990-01-01",
      "address": "北京",
      "signature": "签名"
    }
  }
- **错误响应**：401 或 403（用户不存在于数据库）

#### 2.3.5 修改当前用户信息

- **端点**：`PUT /api/users/me/`
- **鉴权**：Bearer token。
- **请求体**（所有字段可选）：
  {
    "username": "string",
    "email": "string (唯一)",
    "avatar": "string (长度≤6MB)",
    "old_password": "string (修改密码/邮箱时必填)",
    "password": "string (新密码，需与old_password同时提供)",
    "birthday": "YYYY-MM-DD 或 null",
    "address": "string",
    "signature": "string"
  }
- **逻辑细节**：
  - 若提供 `password` 但不提供 `old_password` → 返回 400 `"Old password required to change password"`。
  - 若提供 `old_password` 且提供 `password`：校验旧密码，正确则更新密码。
  - 若提供 `old_password` 但不提供 `password` 且修改了邮箱：视为邮箱变更的身份验证，校验旧密码通过后允许更新邮箱；若并未修改邮箱，则返回 400 要求提供新密码。
  - 邮箱修改时检查唯一性，排除自身。
  - 头像更新时检查字符串长度。
- **成功响应**：200 OK
  {
    "code": 0,
    "info": "Profile updated"
  }
- **错误响应**：
  - 400：`{"code": 1004, "info": "Invalid old password"}`（旧密码错误）
  - 400：`{"code": -2, "info": "Invalid parameters"}`（邮箱重复或参数格式错误）
  - 400：`{"code": -2, "info": "Avatar data too large"}`

#### 2.3.6 注销账户

- **端点**：`DELETE /api/users/me/`
- **鉴权**：Bearer token。
- **成功响应**：204 No Content（无响应体）
- **错误响应**：401/403

#### 2.3.7 搜索用户

- **端点**：`GET /api/users/search/`
- **鉴权**：Bearer token。
- **查询参数**：`?q=<keyword>` 或 `?email=<email>`，至少提供一个。
  - `email` 优先，使用精确匹配（忽略大小写）；`q` 使用用户名模糊匹配（包含）。
- **逻辑**：排除当前用户自己和已有好友，取排序后前 50 条。
- **成功响应**：200 OK
  {
    "code": 0,
    "data": [
      {
        "user_id": 2,
        "username": "bob",
        "avatar": "",
        "email": "bob@test.com",
        "signature": "你好"
      }
    ]
  }
- **错误响应**：401 无效 JWT。

### 2.4 认证与通用错误

| 状态码 | code  | 含义 |
|--------|-------|------|
| 201    | 0     | 注册成功 |
| 200    | 0     | 操作成功 |
| 204    | 无    | 注销成功 |
| 400    | 1001  | 用户名已存在 |
| 400    | 1002  | 邮箱已注册 |
| 400    | 1004  | 旧密码错误 |
| 400    | -2    | 参数校验失败（如缺少字段、格式错误、头像过大等） |
| 401    | 1003 / 2 | 登录凭证无效 / JWT 无效或过期 |
| 401    | 2     | Authorization 头缺失或 JWT 无效/过期 |
| 403    | 3     | 用户不存在（JWT 有效但用户已删除） |
| 405    | -     | 请求方法不允许（返回 `BAD_METHOD` 的具体响应） |

---

## 3. 数据库设计文档

### 3.1 核心数据模型

模块仅包含一个自定义用户模型 `User`，继承自 Django 的 `AbstractUser`。

### 3.2 User 表结构

| 字段名 | 类型 | 约束 | 描述 |
|--------|------|------|------|
| `id` | `AutoField` | 主键，自动生成 | 唯一标识 |
| `username` | `CharField` | 必填，最大长度 150 | 用户名 |
| `email` | `EmailField` | **唯一**，必填 | 登录凭证，用于标识用户 |
| `password` | `CharField` | Django 密码哈希存储 | 用户密码哈希 |
| `avatar` | `TextField` | 可空 | 头像链接或 Base64 数据 URL，最大长度受应用层限制（6MB） |
| `birthday` | `DateField` | 可空 | 生日 |
| `address` | `CharField(max_length=255)` | 可空 | 住址 |
| `signature` | `CharField(max_length=255)` | 可空 | 个性签名 |
| `is_active` | `BooleanField` | 默认 `True` | 账户是否激活 |
| `is_staff` | `BooleanField` | 默认 `False` | 是否可访问 admin |
| `is_superuser` | `BooleanField` | 默认 `False` | 超级用户权限 |
| `date_joined` | `DateTimeField` | 自动设置 | 注册时间 |
| `last_login` | `DateTimeField` | 自动更新 | 最后登录时间 |

**关键设计**：
- `USERNAME_FIELD = 'email'`：将邮箱作为唯一登录标识，而不是传统的用户名。
- `REQUIRED_FIELDS = ['username']`：创建超级用户时额外要求提供用户名。
- `avatar` 使用 `TextField` 以支持较长的 Base64 字符串，前端限制原图约 4MB，服务端限制字符串最大长度 6MB（`MAX_AVATAR_DATA_URL_LEN`）。
- 继承了 `AbstractUser` 的所有字段和权限系统，便于与 Django Admin 集成。

### 3.3 约束与索引

- **唯一约束**：`email` 字段在数据库层面设置为 `unique=True`，确保邮箱全系统唯一。
- Django 自动为 `username` 创建唯一约束（来自 `AbstractUser`）。
- 无自定义复合索引。

### 3.4 表间关系

- 作为系统的核心用户表，`User` 被其他模块（如 `friends`、`chat`）通过外键引用。`friends.Friendship` 通过 `from_user` 和 `to_user` 两个外键关联 `User`。
- 没有其他的表内自引用或关联表。

### 3.5 管理后台配置

`admin.py` 当前仅包含基本注册代码 `admin.site.register(User)`，无自定义 `ModelAdmin`。可根据后续需求添加自定义展示和搜索。

---

## 4. 部署与测试

- **测试命令**：`python manage.py test users`
- **测试类**：`UserAuthAPITestCase(TestCase)`，包含 9 个用例，覆盖注册、登录、登出、获取/修改/删除个人信息、搜索用户等全部端点。
- **依赖**：`friends` 模块的 `FriendService` 需要在测试环境中可用（搜索接口依赖）。
- **数据库迁移**：运行 `python manage.py makemigrations users` 和 `python manage.py migrate` 创建用户表。

此文档基于当前代码版本生成，后续如有新增接口或模型变更，应同步更新。