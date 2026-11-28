"""Двофакторна автентифікація персоналу: middleware-«шлагбаум» та сторінки налаштування/підтвердження.

Правило: користувач із is_staff (панель керування й /admin/) не бачить нічого, крім сторінок 2FA,
доки не введе код із застосунку-автентифікатора. Прапорець зберігається в сесії разом з id користувача,
а після входу сесійний ключ обертається (cycle_key) — захист від фіксації сесії."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode, url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from booking_project.security import (
    clear_attempts,
    client_ip,
    is_locked,
    register_attempt,
    too_many_requests,
)

from . import totp
from .models import TOTPDevice

security_log = logging.getLogger("security")
SESSION_KEY = "twofa_verified_user"
LIMIT, WINDOW = 6, 10 * 60   # 6 хибних кодів за 10 хв на акаунт і на IP


def is_verified(request):
    return request.session.get(SESSION_KEY) == request.user.pk


class StaffTwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _exempt(path):
        static = ("/" + settings.STATIC_URL.lstrip("/"), "/" + settings.MEDIA_URL.lstrip("/"))
        return path.startswith(static) or path in {
            reverse("twofa_setup"), reverse("twofa_verify"), reverse("logout"),
        }

    def __call__(self, request):
        if getattr(settings, "REQUIRE_STAFF_2FA", False):
            user = getattr(request, "user", None)
            if (user is not None and user.is_authenticated and user.is_staff
                    and not is_verified(request) and not self._exempt(request.path)):
                device = TOTPDevice.objects.filter(user=user, confirmed=True).exists()
                target = reverse("twofa_verify" if device else "twofa_setup")
                nxt = request.get_full_path() if request.method == "GET" else ""
                return redirect(f"{target}?{urlencode({'next': nxt})}" if nxt else target)
        return self.get_response(request)


def _safe_next(request):
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return reverse("staff_dashboard")


def _readable(secret):
    return " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))


def _secret(device):
    """Секрет у відкритому вигляді; None, якщо його не вдалося розшифрувати (змінено DJANGO_FIELD_KEY)."""
    try:
        return device.secret
    except Exception:
        security_log.error("2FA secret for user=%s cannot be decrypted (field key changed?)", device.user_id)
        return None


def _check_code(request, device, code):
    """Перевіряє код з лімітами спроб і захистом від повторного використання. True/False."""
    ip = client_ip(request)
    for scope, key in (("2fa-user", str(request.user.pk)), ("2fa-ip", ip)):
        locked, retry = is_locked(scope, key, LIMIT, WINDOW)
        if locked:
            security_log.warning("2FA throttled user=%s ip=%s", request.user.pk, ip)
            raise _Locked(retry)
    secret = _secret(device)
    step = totp.verify(secret, code, last_step=device.last_used_step) if secret else None
    ok = False
    if step is not None:
        # Атомарно «займаємо» крок: якщо інший запит уже використав цей код, оновлено 0 рядків.
        with transaction.atomic():
            ok = TOTPDevice.objects.filter(pk=device.pk, last_used_step__lt=step).update(last_used_step=step) == 1
    if ok:
        clear_attempts("2fa-user", str(request.user.pk))
        clear_attempts("2fa-ip", ip)
        request.session[SESSION_KEY] = request.user.pk
        request.session.cycle_key()
        security_log.info("2FA passed user=%s ip=%s", request.user.pk, ip)
    else:
        register_attempt("2fa-user", str(request.user.pk), WINDOW)
        register_attempt("2fa-ip", ip, WINDOW)
        security_log.info("2FA failed user=%s ip=%s", request.user.pk, ip)
    return ok


class _Locked(Exception):
    def __init__(self, retry_after):
        self.retry_after = retry_after


@never_cache
@login_required
def twofa_setup(request):
    if not request.user.is_staff:
        raise PermissionDenied("2FA потрібна лише персоналу.")
    device = TOTPDevice.objects.filter(user=request.user).first()
    if device and device.confirmed and not is_verified(request):
        return redirect(f"{reverse('twofa_verify')}?{urlencode({'next': _safe_next(request)})}")
    if device is None or _secret(device) is None:
        TOTPDevice.objects.filter(user=request.user).delete()
        device = TOTPDevice.objects.create(user=request.user, secret=totp.generate_secret())
    secret = _secret(device)

    if request.method == "POST":
        try:
            ok = _check_code(request, device, request.POST.get("code", ""))
        except _Locked as lock:
            return too_many_requests("Забагато невірних кодів. Спробуйте пізніше.", request, lock.retry_after)
        if ok:
            if not device.confirmed:
                TOTPDevice.objects.filter(pk=device.pk).update(confirmed=True)
                messages.success(request, "Двофакторний захист увімкнено. Тепер при кожному вході потрібен код із застосунку.")
            return redirect(_safe_next(request))
        messages.error(request, "Невірний код. Перевірте, що годинник на телефоні точний, і спробуйте ще раз.")

    uri = totp.provisioning_uri(secret, request.user.get_username(), settings.TWOFA_ISSUER)
    return render(request, "accounts/twofa_setup.html", {
        "secret": _readable(secret), "qr_svg": totp.qr_svg(uri), "otpauth_uri": uri,
        "reconfigure": device.confirmed, "next": _safe_next(request),
    })


@never_cache
@login_required
def twofa_verify(request):
    if not request.user.is_staff:
        raise PermissionDenied("2FA потрібна лише персоналу.")
    device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
    if device is None:
        return redirect("twofa_setup")
    if is_verified(request):
        return redirect(_safe_next(request))
    if request.method == "POST":
        try:
            ok = _check_code(request, device, request.POST.get("code", ""))
        except _Locked as lock:
            return too_many_requests("Забагато невірних кодів. Спробуйте пізніше.", request, lock.retry_after)
        if ok:
            return redirect(_safe_next(request))
        messages.error(request, "Невірний або вже використаний код.")
    return render(request, "accounts/twofa_verify.html", {"next": _safe_next(request)})
