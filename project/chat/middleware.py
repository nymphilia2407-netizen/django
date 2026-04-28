from urllib.parse import parse_qs
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from django.conf import settings
import jwt

from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model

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

            # 解码 JWT（增加异常区分）
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=["HS256"]
            )

            user_id = payload.get("user_id")

            if not user_id:
                scope["user"] = AnonymousUser()
            else:
                scope["user"] = await get_user(user_id)

        except jwt.ExpiredSignatureError:
            scope["user"] = AnonymousUser()

        except jwt.InvalidTokenError:
            scope["user"] = AnonymousUser()

        except Exception:
            scope["user"] = AnonymousUser()

        return await super().__call__(scope, receive, send)