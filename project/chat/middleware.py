from urllib.parse import parse_qs
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser

from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from utils.utils_jwt import check_jwt_token

User = get_user_model()


@database_sync_to_async
def get_user(user_id):
    try:
        user = User.objects.get(id=user_id)

        # 检查用户是否激活
        if not user.is_active:
            return AnonymousUser()

        return user
    except User.DoesNotExist:
        return AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        try:
            query_string = scope.get("query_string", b"").decode()
            query_params = parse_qs(query_string)

            token_list = query_params.get("token")

            if not token_list:
                scope["user"] = AnonymousUser()
                return await super().__call__(scope, receive, send)

            token = token_list[0]

            # 与 HTTP 接口复用同一 JWT 校验逻辑，避免标准 JWT 与自定义 JWT 不一致
            payload = check_jwt_token(token)
            if payload is None:
                scope["user"] = AnonymousUser()
                return await super().__call__(scope, receive, send)

            user_id = payload.get("user_id")
            if not user_id and isinstance(payload.get("data"), dict):
                user_id = payload["data"].get("user_id")

            if not user_id:
                scope["user"] = AnonymousUser()
            else:
                scope["user"] = await get_user(user_id)

        except Exception:
            scope["user"] = AnonymousUser()

        return await super().__call__(scope, receive, send)