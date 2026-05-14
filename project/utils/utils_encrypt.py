import base64
from cryptography.fernet import Fernet
from django.conf import settings
def _get_cipher():
    key=settings.ENCRYPTION_KEY.encode('utf-8')
    # 确保密钥是有效的 Fernet key（32位 base64）
    # 如果密钥长度不是 32 字节 base64，则生成一个（兼容旧数据）
    try:
        return Fernet(key)
    except Exception:
        # 为避免迁移失败，如果格式不对，使用密钥哈希后重新生成一个固定的 key
        import hashlib
        hashed=hashlib.sha256(key).digest()
        new_key=base64.urlsafe_b64encode(hashed)
        return Fernet(new_key)
_cipher=None
def get_cipher():
    global _cipher
    if _cipher is None:
        _cipher=_get_cipher()
    return _cipher
def encrypt_message(content: str)->str:
    """加密消息内容，返回 base64 字符串"""
    if not content:
        return ''
    cipher=get_cipher()
    return cipher.encrypt(content.encode()).decode()
def decrypt_message(encrypted: str)->str:
    """解密消息内容"""
    if not encrypted:
        return ''
    cipher=get_cipher()
    try:
        return cipher.decrypt(encrypted.encode()).decode()
    except Exception:
        # 如果解密失败（例如明文数据未加密），返回原值（兼容旧数据）
        return encrypted