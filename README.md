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
```
每个模块下维护一份report方便开发。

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
    python3 manage.py runserver
    ```

    服务将默认运行在 `http://127.0.0.1:8000/`。

## 运行测试

要运行特定应用的测试（例如 `users` 应用），请使用以下命令：

```bash
python3 manage.py test users
```

