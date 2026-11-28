"""
Власні засоби безпеки проєкту: CSP з nonce, заголовки захисту, rate limiting.
Жодних зовнішніх залежностей — усе на стандартному Django cache framework,
тож працює з locmem (за замовчуванням) і з Redis/Memcached, якщо їх підключити в CACHES.
"""
import ipaddress
import logging
import secrets
import time
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render

security_log = logging.getLogger("security")


# ---------------------------------------------------------------------------
# HTTP-заголовки захисту (крім того, що вже ставить SecurityMiddleware)
# ---------------------------------------------------------------------------
class SecurityHeadersMiddleware:
    """CSP з одноразовим nonce для інлайн-скриптів (без 'unsafe-inline' у script-src)
    та Permissions-Policy. Дозволені лише домени, які реально використовує шаблон."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(16)
        response = self.get_response(request)
        csp = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{request.csp_nonce}' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "object-src 'none'"
        )
        if not settings.DEBUG:
            csp += "; upgrade-insecure-requests"
        response.setdefault("Content-Security-Policy", csp)
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=(), payment=()")
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        user = getattr(request, "user", None)
        if getattr(user, "is_authenticated", False) and not self._is_asset(request.path):
            # Приватні сторінки не повинні осідати в кеші браузера чи проксі.
            response["Cache-Control"] = "no-store, private"
            response["Vary"] = "Cookie"
        return response

    @staticmethod
    def _is_asset(path):
        prefixes = ("/" + settings.STATIC_URL.lstrip("/"), "/" + settings.MEDIA_URL.lstrip("/"))
        return path.startswith(prefixes)


# ---------------------------------------------------------------------------
# Rate limiting (анти-брутфорс) без зовнішніх пакетів
# ---------------------------------------------------------------------------
def client_ip(request):
    """IP клієнта. X-Forwarded-For враховується лише від довіреного проксі,
    інакше заголовок можна підробити й обійти ліміти."""
    remote = request.META.get("REMOTE_ADDR", "unknown")
    if remote in getattr(settings, "TRUSTED_PROXIES", ()):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return remote


def is_locked(scope, key, limit, window_seconds):
    """Перевіряє ліміт спроб (login/register/…) для пари (scope, key) за вікно часу.
    Повертає (locked: bool, retry_after_seconds: int)."""
    cache_key = f"ratelimit:{scope}:{key}"
    data = cache.get(cache_key)
    now = time.time()
    if not data:
        return False, 0
    count, first_ts = data
    if now - first_ts > window_seconds:
        return False, 0
    if count >= limit:
        return True, int(window_seconds - (now - first_ts))
    return False, 0


def register_attempt(scope, key, window_seconds):
    """Фіксує невдалу спробу. Викликати лише після провалу (невірний пароль тощо),
    щоб не блокувати людей, які просто кілька разів зайшли під правильними даними."""
    cache_key = f"ratelimit:{scope}:{key}"
    data = cache.get(cache_key)
    now = time.time()
    if not data or now - data[1] > window_seconds:
        cache.set(cache_key, (1, now), timeout=window_seconds)
    else:
        count, first_ts = data
        cache.set(cache_key, (count + 1, first_ts), timeout=window_seconds)


def clear_attempts(scope, key):
    cache.delete(f"ratelimit:{scope}:{key}")


def too_many_requests(message, request=None, retry_after=None, as_json=False):
    """429 Too Many Requests. З request — гарна сторінка, as_json — для fetch/AJAX, інакше простий текст."""
    if as_json:
        response = JsonResponse({"ok": False, "message": message}, status=429)
    elif request is not None:
        response = render(request, "429.html", {"message": message, "retry_minutes": (int(retry_after) // 60 + 1) if retry_after else None}, status=429)
    else:
        response = HttpResponse(message, status=429, content_type="text/plain; charset=utf-8")
    if retry_after:
        response["Retry-After"] = str(max(int(retry_after), 1))
    return response


def throttle(scope, limit, window_seconds, *, methods=None, per_user=False, as_json=False):
    """Декоратор: не більше `limit` запитів за `window_seconds` з одного IP (або від одного
    користувача, якщо per_user). На відміну від is_locked/register_attempt, що рахують лише
    невдачі, тут рахується кожен запит — для «дорогих» ендпоїнтів (бронювання, календар, API).
    methods=("POST",) — лімітувати лише вказані методи."""

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if methods and request.method not in methods:
                return view(request, *args, **kwargs)
            user = getattr(request, "user", None)
            if per_user and getattr(user, "is_authenticated", False):
                ident = f"u{user.pk}"
            else:
                ident = client_ip(request)
            locked, retry_after = is_locked(scope, ident, limit, window_seconds)
            if locked:
                security_log.warning("Throttled scope=%s ident=%s path=%s retry_after=%ss", scope, ident, request.path, retry_after)
                return too_many_requests("Забагато запитів. Спробуйте трохи пізніше.", request, retry_after, as_json=as_json)
            register_attempt(scope, ident, window_seconds)
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


# ---------------------------------------------------------------------------
# Адмінка лише з дозволених IP
# ---------------------------------------------------------------------------
class AdminIPAllowlistMiddleware:
    """Якщо задано DJANGO_ADMIN_ALLOWED_IPS, шлях адмінки відповідає 404 усім іншим адресам —
    сторонній навіть не дізнається, що тут адмінка. IP беремо через client_ip (довірений проксі)."""

    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _networks():
        nets = []
        for raw in getattr(settings, "ADMIN_ALLOWED_IPS", ()):
            try:
                nets.append(ipaddress.ip_network(raw, strict=False))
            except ValueError:
                security_log.error("DJANGO_ADMIN_ALLOWED_IPS: некоректний запис %r проігноровано", raw)
        return nets

    def __call__(self, request):
        if getattr(settings, "ADMIN_ALLOWED_IPS", None) and request.path.startswith("/" + settings.ADMIN_URL):
            try:
                ip = ipaddress.ip_address(client_ip(request))
            except ValueError:
                ip = None
            if ip is None or not any(ip in net for net in self._networks()):
                security_log.warning("Admin access denied by IP allowlist: ip=%s path=%s", client_ip(request), request.path)
                raise Http404
        return self.get_response(request)


def throttle_admin_login(view):
    """Той самий анти-брутфорс, що й на основному вході, для /admin/login/."""
    limit, window = 10, 5 * 60

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != "POST":
            return view(request, *args, **kwargs)
        ip = client_ip(request)
        locked, retry_after = is_locked("admin-login", ip, limit, window)
        if locked:
            security_log.warning("Admin login throttled for ip=%s retry_after=%ss", ip, retry_after)
            return too_many_requests("Забагато спроб входу. Спробуйте ще раз пізніше.", request, retry_after)
        response = view(request, *args, **kwargs)
        if request.user.is_authenticated:
            clear_attempts("admin-login", ip)
        else:
            register_attempt("admin-login", ip, window)
            security_log.info("Failed admin login from ip=%s", ip)
        return response

    return wrapped