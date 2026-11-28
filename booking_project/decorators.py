"""Декоратор для view, доступних лише персоналу: повертає 403, а не мовчазний
редирект, якщо користувач автентифікований, але не staff. Анонімів усе ж
веде на логін, як очікує @login_required."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def staff_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url="login")
        if not (request.user.is_active and request.user.is_staff):
            raise PermissionDenied("Ця сторінка доступна лише персоналу.")
        return view_func(request, *args, **kwargs)
    return wrapped
