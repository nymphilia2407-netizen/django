# `users` 模块开发文档

本文档旨在详细阐述 `users` 应用模块的设计与实现，为后续的开发、测试和维护提供清晰的指引。

## 1. 模块概述

`users` 模块是即时通讯系统的核心基础，负责管理所有与用户相关的功能。目前，它主要实现了以下三个核心功能：

1.  **用户注册**：允许新用户创建账户。
2.  **用户登录**：验证用户身份并提供访问令牌 (JWT)。
3.  **用户信息管理**：允许登录用户获取和更新自己的个人信息。

本模块遵循 RESTful API 设计原则，所有接口均返回统一格式的 JSON 数据。

---

## 2. 数据模型 (`models.py`)

本模块定义了一个核心数据模型：`User`。

### `User` 模型

该模型继承自 Django 内置的 `AbstractUser`，并在其基础上进行了扩展，以满足项目的特定需求。

-   **路径**: `users/models.py`

```python
from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    """用户模型"""
    email = models.EmailField(unique=True, verbose_name='邮箱')
    avatar = models.TextField(blank=True, null=True, verbose_name='头像链接')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.username
```

**字段说明**:

| 字段名          | 类型              | 描述                                                         |
| --------------- | ----------------- | ------------------------------------------------------------ |
| `id`            | `AutoField`       | 主键，由 Django 自动创建。                                   |
| `username`      | `CharField`       | 用户名，必须提供。                                           |
| `password`      | `CharField`       | 哈希后的用户密码，由 Django `AbstractUser` 管理。            |
| `email`         | `EmailField`      | **登录字段**。用户的唯一邮箱，用于登录和身份验证。           |
| `avatar`        | `TextField`       | 用户头像的 URL 链接，可以为空。                              |
| `is_staff`      | `BooleanField`    | 是否为 Django admin 管理员。                                 |
| `is_active`     | `BooleanField`    | 账户是否激活。                                               |
| `date_joined`   | `DateTimeField`   | 用户注册时间。                                               |
| `last_login`    | `DateTimeField`   | 用户最后登录时间。                                           |

**关键设计**:

-   使用 `email` 作为 `USERNAME_FIELD`，意味着用户将使用邮箱地址进行登录，这在现代 Web 应用中是常见做法。
-   `avatar` 字段使用 `TextField` 存储 URL，提供了灵活性。

---

## 3. API 视图 (`views.py`)

视图文件包含了所有业务逻辑的实现。

-   **路径**: `users/views.py`

### 3.1 `register(req)` - 用户注册

-   **功能**: 处理新用户的注册请求。
-   **方法**: `POST`
-   **逻辑**:
    1.  接收 `POST` 请求，解析请求体中的 `username`, `password`, `email`。
    2.  检查 `username` 和 `email` 是否已在数据库中存在，如果存在则返回错误。
    3.  使用 `make_password` 对密码进行哈希加密。
    4.  创建并保存新的 `User` 对象。
    5.  返回成功响应。

### 3.2 `login(req)` - 用户登录

-   **功能**: 处理用户登录请求，验证凭证并返回 JWT。
-   **方法**: `POST`
-   **逻辑**:
    1.  接收 `POST` 请求，解析 `email` 和 `password`。
    2.  使用 Django 内置的 `authenticate` 函数验证用户凭证。
    3.  如果验证成功：
        -   调用 `utils.utils_jwt.generate_jwt_token` 生成包含 `user_id` 和 `username` 的 JWT。
        -   返回包含 `token`, `user_id`, `username`, `avatar` 的成功响应。
    4.  如果验证失败，返回 "Invalid credentials" 错误。

### 3.3 `user_profile(req)` - 获取与修改用户信息

-   **功能**: 允许已登录用户获取或更新自己的个人资料。
-   **方法**: `GET`, `PUT`
-   **鉴权**: 需要在请求头中提供有效的 JWT (`Authorization: Bearer <token>`)。
-   **逻辑**:
    1.  从请求头 `Authorization` 中获取 JWT。
    2.  调用 `utils.utils_jwt.check_jwt_token` 验证令牌的有效性。如果无效，返回 401 错误。
    3.  从 JWT 的载荷 (payload) 中获取 `user_id`，并查询对应的用户对象。
    4.  **如果方法为 `GET`**:
        -   返回包含 `user_id`, `username`, `email`, `avatar` 的用户详细信息。
    5.  **如果方法为 `PUT`**:
        -   解析请求体中的 `username` 和/或 `avatar`。
        -   如果提供了 `username`，检查其是否已被其他用户占用。
        -   更新 `user` 对象的相应字段并保存。
        -   返回更新成功的响应。

---

## 4. URL 路由 (`urls.py`)

此文件定义了 `users` 模块的 API 端点。

-   **路径**: `users/urls.py`

```python
from django.urls import path
from . import views

urlpatterns = [
    path('register', views.register, name='register'),
    path('login', views.login, name='login'),
    path('me', views.user_profile, name='user_profile'),
]
```

**路由映射**:

| 完整路径          | 视图函数         | `name`         | 描述               |
| ----------------- | ---------------- | -------------- | ------------------ |
| `/api/auth/register` | `views.register` | `register`     | 用户注册           |
| `/api/auth/login`    | `views.login`    | `login`        | 用户登录           |
| `/api/users/me`      | `views.user_profile` | `user_profile` | 获取/修改当前用户信息 |

*注意：完整路径的前缀 (`/api/auth/` 和 `/api/users/`) 是在项目主 `urls.py` (`bigHW/urls.py`) 中定义的。*

---

## 5. 单元测试 (`tests.py`)

为了保证代码质量和功能的稳定性，我们为 `users` 模块编写了全面的单元测试。

-   **路径**: `users/tests.py`

**测试覆盖范围**:

-   **`test_register_success`**: 测试用户能否成功注册。
-   **`test_register_duplicate_email`**: 测试使用已存在的邮箱注册时是否会失败。
-   **`test_login_success`**: 测试用户能否使用正确的凭证成功登录并获取 token。
-   **`test_login_fail`**: 测试使用错误的密码登录时是否会失败。
-   **`test_get_user_profile_success`**: 测试已登录用户能否成功获取自己的信息。
-   **`test_get_user_profile_no_auth`**: 测试在未提供 token 的情况下访问个人信息接口是否会失败。
-   **`test_update_user_profile_success`**: 测试用户能否成功更新自己的用户名和头像。

**如何运行测试**:

在项目根目录 (`project/`) 下执行以下命令：

```bash
python3 manage.py test users
```

所有测试均已通过，确保了当前功能的正确性。
