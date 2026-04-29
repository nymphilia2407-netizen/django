# Friends 模块开发文档

## 模块概述

`friends` 是 Django 应用，用于管理用户之间的好友关系。它支持发送/接受/拒绝好友请求、查询好友列表、删除好友等功能，并提供了完整的 Admin 后台管理界面。模块基于 JWT 进行身份认证，遵循 RESTful API 设计风格。

---

## 文件结构与功能说明

### 1. `models.py` – 数据模型

定义了唯一的数据模型 `Friendship`，用于存储用户之间的好友关系及请求状态。

| 字段 | 类型 | 说明 |
|------|------|------|
| `from_user` | ForeignKey (User) | 发起好友请求的用户，related_name=`sent_requests` |
| `to_user` | ForeignKey (User) | 接收好友请求的用户，related_name=`received_requests` |
| `status` | CharField(choices) | 状态：`pending`（待处理）、`accepted`（已接受）、`rejected`（已拒绝） |
| `created_at` | DateTimeField | 请求创建时间（自动） |
| `updated_at` | DateTimeField | 最后更新时间（自动） |

**元数据**：
- `unique_together = ('from_user', 'to_user')`：确保同一对用户之间只存在一条关系记录。
- `__str__` 方法返回格式：`"{from_user} -> {to_user} ({status})"`

---

### 2. `admin.py` – 后台管理配置

为 `Friendship` 模型定制了 Django Admin 界面，提升管理效率和安全性。

| 功能 | 实现方式 |
|------|----------|
| **列表展示** | `list_display` 包含 `id`, `relation`（自定义格式化显示）、`from_user`、`to_user`、`status`、`is_friend`（布尔图标）、`created_at`、`updated_at` |
| **搜索** | `search_fields` 支持按发起方/接收方的用户名搜索 |
| **筛选** | `list_filter` 按 `status` 和 `created_at` 过滤 |
| **排序** | 默认按 `created_at` 降序 |
| **性能优化** | `get_queryset` 使用 `select_related` 预加载两个外键用户对象 |
| **可视化增强** | `relation` 显示 “from_user → to_user”；`is_friend` 将 `status=='accepted'` 渲染为布尔图标 |
| **权限控制** | `has_add_permission` 禁止手动新增；`has_delete_permission` 仅超级管理员可删除；`has_change_permission` 开发阶段开放修改 |
| **只读字段** | `readonly_fields` 防止误操作 `from_user`, `to_user`, `created_at`, `updated_at` |
| **批量操作** | `actions` 支持批量将请求标记为“已接受”或“已拒绝” |

---

### 3. `views.py` – API 视图

所有视图均要求用户已通过 JWT 认证（`jwt_required` 装饰器），并统一使用 `utils` 中的响应/请求辅助函数。

#### 认证装饰器 `jwt_required`

- 从请求头 `Authorization: Bearer <token>` 解析 JWT
- 验证 token 有效性，若无效返回 401
- 根据 `payload["user_id"]` 获取用户对象，注入 `req.user`
- 若用户不存在返回 403

#### 视图函数列表

| 函数 | 路由 (见 urls.py) | 方法 | 功能 |
|------|------------------|------|------|
| `get_friend_list` | `/` | GET | 返回当前用户的好友列表（仅包含 `user_id` 和 `username`） |
| `send_friend_request` | `/requests/send` | POST | 发送好友请求，请求体含 `target_user_id`，校验合法性后调用 Service |
| `get_received_requests` | `/requests` | GET | 返回当前用户收到的所有待处理请求（包含请求ID、发起人信息、创建时间） |
| `accept_friend_request` | `/requests/<int:request_id>/accept` | POST | 接受指定的好友请求 |
| `reject_friend_request` | `/requests/<int:request_id>/reject` | POST | 拒绝指定的好友请求 |
| `delete_friend` | `/<int:user_id>` | DELETE | 删除与指定用户的好友关系（双向删除） |

**统一错误处理**：
- 非允许的 HTTP 方法 → `BAD_METHOD`
- 参数缺失/类型错误 → `request_failed(400, ...)`
- 用户不存在 → `request_failed(404, ...)`
- 业务逻辑异常（如重复请求、不是好友等）→ `request_failed(400, str(e))`

> 注：具体业务逻辑（如检查重复请求、更新双向状态等）委托给 `FriendService`（位于 `services/friend_service.py`，未在本次提供内容中）。

---

### 4. `urls.py` – URL 路由配置

定义了所有 API 端点及其对应的视图函数：

| URL 模式 | 视图函数 | 说明 |
|----------|----------|------|
| `/` | `get_friend_list` | 获取好友列表 |
| `/requests` | `get_received_requests` | 获取收到的请求 |
| `/requests/send` | `send_friend_request` | 发送好友请求 |
| `/requests/<int:request_id>/accept` | `accept_friend_request` | 接受请求 |
| `/requests/<int:request_id>/reject` | `reject_friend_request` | 拒绝请求 |
| `/<int:user_id>` | `delete_friend` | 删除好友 |

所有路由均不包含应用前缀（前缀应在项目根 `urls.py` 中通过 `include('friends.urls')` 添加）。

---

### 5. `apps.py` – 应用配置

标准 Django 应用配置类 `FriendsConfig`：
- `default_auto_field = 'django.db.models.BigAutoField'`
- `name = 'friends'`

---

### 6. `tests.py` – 单元测试

当前为空文件，未编写任何测试用例。建议后续补充：
- 模型约束测试
- API 各端点的认证、正常流程、异常流程测试
- Service 层的业务逻辑测试

---

## 依赖模块说明

- **认证**：`utils.utils_jwt.check_jwt_token` – JWT 校验函数
- **请求/响应**：`utils.utils_request` – 提供 `BAD_METHOD`, `request_failed`, `request_success`
- **参数校验**：`utils.utils_require.CheckRequire`, `require` – 装饰器与参数提取工具
- **业务服务**：`friends.services.friend_service.FriendService` – 封装了所有好友关系逻辑（如创建请求、查重、接受/拒绝、删除等）

---

## 总结

`friends` 模块完整实现了社交应用中常见的好友管理功能，具备以下特点：

- **清晰的模型设计**：使用唯一约束保证单向关系不重复，状态字段管理请求生命周期。
- **安全的 API**：JWT 认证保护所有接口，细粒度错误返回。
- **便捷的后台管理**：定制化 Admin 列表、搜索过滤、权限控制及批量操作。
- **规范的结构**：遵守 Django 应用最佳实践，将业务逻辑抽离到 Service 层（未提供但已预留接口）。

该模块可方便地集成到任何使用 Django + JWT 认证的项目中。