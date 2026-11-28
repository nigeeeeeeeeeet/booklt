"""AES-256-GCM шифрування персональних даних у БД (гість, email).

Ключ: DJANGO_FIELD_KEY (base64 32 байти або парольна фраза), інакше
виводиться з SECRET_KEY через HKDF. Формат: enc1:<base64url(nonce|ct|tag)>.
"""
import base64
import os
from functools import lru_cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

PREFIX = "enc1:"


@lru_cache(maxsize=1)
def _aesgcm():
    raw = getattr(settings, "FIELD_ENCRYPTION_KEY", "") or ""
    if raw:
        try:
            key = base64.urlsafe_b64decode(raw)
        except Exception:
            key = b""
        if len(key) != 32:
            key = _derive(raw.encode("utf-8"), b"bookit-field-key")
    else:
        key = _derive(settings.SECRET_KEY.encode("utf-8"), b"bookit-secret-key")
    return AESGCM(key)


def _derive(secret: bytes, salt: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b"aes-256-gcm").derive(secret)


def encrypt(value):
    if value is None:
        return None
    text = str(value)
    if text.startswith(PREFIX):
        return text
    nonce = os.urandom(12)
    blob = nonce + _aesgcm().encrypt(nonce, text.encode("utf-8"), None)
    return PREFIX + base64.urlsafe_b64encode(blob).decode("ascii")


def decrypt(value):
    if value is None:
        return None
    text = str(value)
    if not text.startswith(PREFIX):
        return text
    blob = base64.urlsafe_b64decode(text[len(PREFIX):])
    return _aesgcm().decrypt(blob[:12], blob[12:], None).decode("utf-8")