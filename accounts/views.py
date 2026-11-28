import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from booking_project.security import (
    client_ip,
    is_locked,
    register_attempt,
    too_many_requests,
    clear_attempts,
)

from .forms import LoginForm, RegisterForm

security_log = logging.getLogger("security")

# Анти-брутфорс: скільки невдалих спроб дозволено з одного IP за вікно часу,
# перш ніж тимчасово заблокувати подальші спроби саме з цього IP (акаунт не блокується,
# блокується лише джерело запитів — так законний власник не втрачає доступ назавжди).
LOGIN_LIMIT, LOGIN_WINDOW = 10, 5 * 60
REGISTER_LIMIT, REGISTER_WINDOW = 5, 10 * 60


class CustomLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        ip = client_ip(request)
        # Ліміт і по IP, і по імені акаунта — щоб брутфорс не обходився ротацією IP.
        username = request.POST.get("username", "").strip().lower()
        locked, retry_after = is_locked("login", ip, LOGIN_LIMIT, LOGIN_WINDOW)
        if not locked and username:
            locked, retry_after = is_locked("login-user", username, LOGIN_LIMIT, LOGIN_WINDOW)
        if locked:
            security_log.warning("Login throttled for ip=%s retry_after=%ss", ip, retry_after)
            messages.error(request, f"Забагато спроб входу. Спробуйте ще раз через {retry_after // 60 + 1} хв.")
            return render(request, self.template_name, {"form": self.get_form()})
        response = super().post(request, *args, **kwargs)
        if not request.user.is_authenticated:
            register_attempt("login", ip, LOGIN_WINDOW)
            if username:
                register_attempt("login-user", username, LOGIN_WINDOW)
            security_log.info("Failed login attempt from ip=%s", ip)
        else:
            clear_attempts("login", ip)
            if username:
                clear_attempts("login-user", username)
        return response


def register(request):
    if request.user.is_authenticated:
        return redirect("room_list")

    ip = client_ip(request)
    if request.method == "POST":
        locked, retry_after = is_locked("register", ip, REGISTER_LIMIT, REGISTER_WINDOW)
        if locked:
            security_log.warning("Register throttled for ip=%s retry_after=%ss", ip, retry_after)
            messages.error(request, f"Забагато спроб реєстрації. Спробуйте ще раз через {retry_after // 60 + 1} хв.")
            return render(request, "registration/register.html", {"form": RegisterForm()})

    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            login(request, user)
            clear_attempts("register", ip)
            security_log.info("New user registered: %s from ip=%s", user.username, ip)
            messages.success(request, "Реєстрація успішна. Ласкаво просимо!")
            return redirect("room_list")
        register_attempt("register", ip, REGISTER_WINDOW)
    return render(request, "registration/register.html", {"form": form})
