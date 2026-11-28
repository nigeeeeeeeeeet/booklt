from django.contrib.auth.views import LogoutView
from django.urls import path

from . import twofa, views

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.CustomLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("2fa/setup/", twofa.twofa_setup, name="twofa_setup"),
    path("2fa/verify/", twofa.twofa_verify, name="twofa_verify"),
]
