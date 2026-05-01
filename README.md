# 即时通讯系统后端 (Django)

本项目是基于 Django 实现的即时通讯系统后端。

## 项目结构

```
.
├── project/              # Django 项目主目录
│   ├── bigHW/            # 项目配置 (settings.py, urls.py)
│   ├── users/            # 用户认证与管理模块
│   ├── friends/          # 好友关系模块 (待实现)
│   ├── chat/             # 实时聊天模块 (待实现)
│   ├── utils/            # 通用工具函数 (JWT, 请求处理等)
│   └── manage.py         # Django 管理脚本
├── 后端api.md          # 详细的 API 文档
├── 后端需求文档.md     # 后端需求分析文档
└── README.md             # 本文档
└── sonar-project.properties # SonarQube 项目配置文件
```
每个模块下维护一份report方便开发。

### users/
- `models.py`: 定义了继承自 `AbstractUser` 的自定义 `User` 模型，添加了 `avatar` 字段，并使用 `email` 作为登录凭证。
- `views.py`: 实现了用户注册、登录、获取和更新个人信息的 API 视图。
- `urls.py`: 配置了用户模块相关的 URL 路由。
- `tests.py`: 包含了对 `views.py` 中所有 API 功能的单元测试。
- `users_report.md`: `users` 模块的详细开发文档。
- `migrations/`: 包含了数据库模型 `User` 的迁移文件。

### friends/
- `models.py`: 用于定义好友关系模型，例如好友请求、好友列表等。
- `views.py`: 用于处理添加好友、删除好友、获取好友列表等 API 请求。
- `urls.py`: 配置好友模块相关的 URL 路由。
- `friends_report.md`: `friends` 模块的开发文档。
- `services/`: 包含好友相关的业务逻辑服务层。

### chat/
- `models.py`: 用于定义会话、消息等数据模型。
- `consumers.py`: 用于处理 WebSocket 连接和实时消息收发的核心逻辑 (使用 Django Channels)。
- `routing.py`: 配置 WebSocket 的路由规则。
- `views.py`: 处理聊天模块相关的 HTTP 请求。
- `chat_report.md`: `chat` 模块的开发文档。


## 快速开始

1.  **环境设置**

    进入 Django 项目目录。

    ```bash
    cd project
    ```

    建议在虚拟环境中安装依赖。

2.  **安装依赖**

    ```bash
    pip install -r requirements.txt
    ```

3.  **数据库迁移**

    ```bash
    python3 manage.py makemigrations
    python3 manage.py migrate
    ```

4.  **运行开发服务器**

    ```bash
    python3 manage.py runserver 0.0.0.0:80
    ```

    服务将监听在 `http://127.0.0.1:80/`。

## 运行测试

要运行特定应用的测试（例如 `users` 应用），请使用以下命令：

```bash
python3 manage.py test users
```

## Docker 启动

如果你想用容器运行后端，可以在 `django/` 目录下执行：

```bash
docker compose up --build
```

容器会先执行数据库迁移，然后通过 Daphne 启动 ASGI 服务，默认监听 `http://127.0.0.1:80/`。

