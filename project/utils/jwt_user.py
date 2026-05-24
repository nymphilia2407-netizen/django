"""JWT 鉴权后的用户加载：短 TTL 缓存，减少每个 HTTP/WS 请求的 DB 查询。"""
from django.contrib.auth import get_user_model
from django.core.cache import cache

User = get_user_model()
JWT_USER_CACHE_TTL = 60


def get_user_by_id_cached(user_id):
    cache_key = f"jwt_uid:{user_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached if cached != "__missing__" else None

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        cache.set(cache_key, "__missing__", JWT_USER_CACHE_TTL)
        return None

    cache.set(cache_key, user, JWT_USER_CACHE_TTL)
    return user


def invalidate_user_cache(user_id) -> None:
    cache.delete(f"jwt_uid:{user_id}")
