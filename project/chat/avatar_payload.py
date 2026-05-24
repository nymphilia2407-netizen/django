"""列表/WS 内联头像体积上限（<4MB，与前端 MAX_AVATAR_FILE_BYTES 一致）。"""

INLINE_AVATAR_MAX_LEN = 4 * 1024 * 1024


def compact_inline_avatar(user) -> str:
    if user is None:
        return ""
    av = getattr(user, "avatar", "") or ""
    if len(av) > INLINE_AVATAR_MAX_LEN:
        return ""
    return av
