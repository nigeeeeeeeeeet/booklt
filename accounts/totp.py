"""TOTP (RFC 6238) без сторонніх залежностей: сумісний з Google Authenticator, Authy, 1Password,
Microsoft Authenticator тощо. Секрет — base32, SHA-1, 6 цифр, крок 30 с."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6


def generate_secret():
    """160 біт ентропії, base32 без паддингу (так її очікують застосунки-автентифікатори)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _hotp(secret_b32, counter, digits=DIGITS):
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)


def current_step(at=None):
    return int((time.time() if at is None else at) // STEP)


def code_at(secret_b32, at=None):
    """Код для моменту `at` (для тестів і для сумісності); у проді його рахує застосунок користувача."""
    return _hotp(secret_b32, current_step(at))


def verify(secret_b32, code, *, last_step=0, window=1, at=None):
    """Повертає номер кроку, на якому код збігся, або None.

    window=1 допускає розсинхрон годинника ±30 с. Кроки <= last_step відкидаються: так один
    і той самий код не можна використати двічі (захист від replay при підгляданні)."""
    digits = "".join(ch for ch in str(code) if ch.isdigit())
    if len(digits) != DIGITS:
        return None
    now = current_step(at)
    matched = None
    for offset in range(-window, window + 1):  # перебираємо всі кроки — час відповіді не залежить від збігу
        step = now + offset
        if step > last_step and hmac.compare_digest(_hotp(secret_b32, step), digits):
            matched = step
    return matched


def provisioning_uri(secret_b32, account, issuer):
    label = quote(f"{issuer}:{account}", safe="")
    return (f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer, safe='')}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP}")


def qr_svg(data):
    """Інлайн-SVG з QR-кодом або None, якщо пакет `qrcode` не встановлено (тоді показуємо лише ключ)."""
    try:
        import qrcode
        import qrcode.image.svg

        image = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
        svg = image.to_string().decode("utf-8")
        return svg[svg.index("<svg"):]
    except Exception:
        return None
