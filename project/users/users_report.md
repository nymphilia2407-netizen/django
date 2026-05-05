# `users` 模块开发文档

本文档旨在详细阐述 `users` 应用模块的设计与实现，为后续的开发、测试和维护提供清晰的指引。

## 1. 模块概述

`users` 模块是即时通讯系统的用户基础，负责管理用户账户与认证。目前它实现了以下五个核心功能：

1.  **用户注册**：创建新账户，支持头像上传，校验邮箱与用户名的唯一性。
2.  **用户登录**：验证凭证（邮箱+密码）并签发 JWT 访问令牌。
3.  **用户登出**：校验 JWT 后返回成功，由前端清除本地令牌。
4.  **用户信息管理**：获取、修改当前用户的个人信息（用户名、邮箱、头像、生日、住址、签名）及密码，支持注销账号。
5.  **搜索用户**：根据用户名关键词或邮箱搜索其他用户，自动排除自己及已有好友。

本模块遵循 RESTful API 设计原则，返回统一的 JSON 结构 `{"code": 0, "info": "...", "data": ...}`，身份验证使用 JWT（Bearer Token）。

---

## 2. 数据模型 (`models.py`)

- **路径**: `users/models.py`

### `User` 模型

继承 Django 内置的 `AbstractUser`，在此基础上扩展了即时通讯所需的用户属性。

| 字段名          | 类型            | 描述                                                         |
| --------------- | --------------- | ------------------------------------------------------------ |
| `id`            | `AutoField`     | 主键，Django 自动创建。                                     |
| `username`      | `CharField`     | 用户名，必填。                                               |
| `email`         | `EmailField`    | **唯一登录标识**，用于登录和识别用户。                       |
| `password`      | `CharField`     | 哈希密码，由 Django 管理。                                   |
| `avatar`        | `TextField`     | 头像链接或 Base64 数据 URL，可为空。                         |
| `birthday`      | `DateField`     | 生日，选填。                                                 |
| `address`       | `CharField`     | 住址，选填，最长 255 字符。                                  |
| `signature`     | `CharField`     | 个性签名，选填，最长 255 字符。                              |
| `is_active`     | `BooleanField`  | 账户是否激活（默认激活）。                                   |
| `date_joined`   | `DateTimeField` | 注册时间（自动）。                                           |
| `last_login`    | `DateTimeField` | 最后登录时间（自动）。                                       |

**关键设计**:

- `USERNAME_FIELD = 'email'`：使用邮箱作为登录凭证，符合现代应用习惯。
- `email` 字段设置了 `unique=True`，确保全局唯一。
- `avatar` 字段使用 `TextField` 存储，可容纳较长的 Base64 数据 URL，上传时长限制在 6MB 以内（对应原图约 4MB）。
- `birthday`、`address`、`signature` 提供丰富的个人资料展示，且均为可选项。
- 继承 `AbstractUser` 保留了 Django 内置的权限、组等机制，便于管理后台使用。

---

## 3. API 视图 (`views.py`)

- **路径**: `users/views.py`

视图层统一使用了自定义工具函数和装饰器：

- `@csrf_exempt`：接口在开发/API 场景下豁免 CSRF 保护。
- `@CheckRequire`：自动校验请求体 JSON 格式。
- JWT 解析通过 `check_jwt_token` 与 `generate_jwt_token` 完成。
- 头像长度截断限制在 `MAX_AVATAR_DATA_URL_LEN = 6 * 1024 * 1024`。

### 3.1 `register` – 用户注册

- **方法**: `POST`
- **端点**: `/api/auth/register/`
- **请求体** (JSON):
  - `username` (string, 必填)
  - `password` (string, 必填)
  - `email` (string, 必填，唯一)
  - `avatar` (string, 可选，长度不超过 6MB)
- **逻辑**:
  1. 校验 `username` 和 `email` 是否已被占用，分别返回错误码 `1001` 和 `1002`。
  2. 校验头像字符串长度，若超出限制则拒绝。
  3. 使用 `make_password` 哈希密码，创建用户。
  4. 返回状态码 201 及成功信息。
- **错误码**: `1001`（用户名已存在）、`1002`（邮箱已注册）、`-2`（参数无效/头像过大）。

### 3.2 `login` – 用户登录

- **方法**: `POST`
- **端点**: `/api/auth/login/`
- **请求体** (JSON):
  - `email` (string, 必填)
  - `password` (string, 必填)
- **逻辑**:
  1. 查询邮箱对应的用户，调用 `check_password` 验证密码。
  2. 若失败返回 401、错误码 `1003`。
  3. 成功则调用 `generate_jwt_token` 生成 JWT（负载含 `user_id` 和 `username`）。
  4. 返回 `token`、`user_id`、`username`、`avatar`。
- **错误码**: `1003`（用户名或密码错误）。

### 3.3 `logout` – 用户登出

- **方法**: `POST`
- **端点**: `/api/auth/logout/`
- **鉴权**: 需要请求头携带 `Authorization: Bearer <token>`，校验失败返回 401。
- **逻辑**: JWT 无状态，仅校验令牌有效性，成功后返回 `{"code": 0, "info": "Succeed"}`，由客户端删除本地 Token。

### 3.4 `user_profile` – 获取、修改与注销用户信息

- **方法**: `GET` / `PUT` / `DELETE`
- **端点**: `/api/users/me/`
- **鉴权**: 需要有效 JWT。

#### GET – 获取个人信息

- 返回当前用户的完整资料：
  - `user_id`, `username`, `email`, `avatar`, `birthday`, `address`, `signature`。

#### PUT – 修改个人信息

- **请求体**（全部可选）：
  - `username` (string)
  - `email` (string，需全局唯一)
  - `avatar` (string，长度限制)
  - `old_password` (string，修改密码时必填)
  - `password` (string，新密码，与 `old_password` 同时提供)
  - `birthday` (date string 或 null)
  - `address` (string)
  - `signature` (string)
- **逻辑**:
  1. 若修改密码，需验证旧密码正确（错误码 `1004`）。
  2. 若修改邮箱，检查是否被其他用户占用。
  3. `avatar` 更新时检查长度，其余字段直接赋值。
  4. 保存后返回 `{"code": 0, "info": "Profile updated"}`。
- **错误码**: `1004`（旧密码错误）、`-2`（参数无效、头像过大）。

#### DELETE – 注销账号

- 直接删除当前用户，返回 `204 No Content`。

### 3.5 `search_users` – 搜索用户

- **方法**: `GET`
- **端点**: `/api/users/search/`
- **鉴权**: 需要有效 JWT。
- **查询参数**:
  - `q` (string)：按用户名模糊搜索 (`icontains`)。
  - `email` (string)：按邮箱精确搜索 (`iexact`)。
  - 两者至少提供一个，优先使用 `email`。
- **逻辑**:
  1. 根据参数搜索用户。
  2. 排除当前用户自己。
  3. 调用 `FriendService.get_friends` 获取已有好友 ID 列表，排除已为好友的用户，确保搜索结果仅显示可添加的新用户。
  4. 最多返回 50 条结果，按用户名排序。
- **返回数据**: 列表项包含 `user_id`, `username`, `avatar`, `signature`。

---

## 4. URL 路由 (`urls.py`)

- **路径**: `users/urls.py`

路由分为两组，分别挂载在 `/api/auth/` 和 `/api/users/` 下（由项目主路由拼接）。

| 完整路径               | 视图函数      | 方法             | 描述               |
| ---------------------- | ------------- | ---------------- | ------------------ |
| `/api/auth/register/`  | `register`    | POST             | 用户注册           |
| `/api/auth/login/`     | `login`       | POST             | 用户登录           |
| `/api/auth/logout/`    | `logout`      | POST             | 用户登出           |
| `/api/users/me/`       | `user_profile`| GET / PUT / DELETE | 获取/修改/注销个人信息 |
| `/api/users/search/`   | `search_users`| GET              | 搜索用户           |

---

## 5. 单元测试 (`tests.py`)

- **路径**: `users/tests.py`
- **测试类**: `UserAuthAPITestCase(TestCase)`

提供 **9** 个测试用例，覆盖所有 API 端点，确保注册、登录、信息管理、搜索等功能正确。

**主要测试场景**:

- **注册成功**：验证返回 201，数据库用户创建且密码正确哈希。
- **重复注册**：使用已存在的邮箱返回 400，错误码 `1002`。
- **登录成功**：正确凭证返回 200 并包含 token、username。
- **登录失败**：错误密码返回 401，错误码 `1003`。
- **登出成功**：提供有效 token 返回 200，信息为 “Succeed”。
- **获取个人信息**：已登录用户获取自己的信息，返回字段完整。
- **未授权访问**：无 token 访问个人信息返回 401，错误码 `2`。
- **更新个人信息与密码**：修改用户名、头像、密码后验证数据库字段已更新。
- **注销账号**：删除当前用户，返回 204，数据库中用户不存在。
- **搜索用户**：按关键词搜索，结果包含预期用户，并排除自己。

测试使用 Django 测试客户端，模拟真实 HTTP 请求，并通过 JWT 认证流程。运行测试前需要执行数据库迁移。

**运行测试**:
```bash
python manage.py test users
```