import base64
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from booking_project.security import throttle, too_many_requests

from . import totp
from .models import TOTPDevice

PASSWORD = "Str0ng-pass-12345"
FIXED_STEP = 57_000_000   # фіксуємо «поточний» 30-секундний крок, щоб тест не залежав від годинника


class TOTPAlgorithmTests(SimpleTestCase):
    def test_rfc6238_vectors(self):
        secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
        for at, expected in [(59, "94287082"), (1111111109, "07081804"), (20000000000, "65353130")]:
            self.assertEqual(totp._hotp(secret, totp.current_step(at), digits=8), expected)

    def test_code_is_single_use_and_window_limited(self):
        secret = totp.generate_secret()
        at = 1_700_000_000
        code = totp.code_at(secret, at)
        step = totp.verify(secret, code, at=at)
        self.assertEqual(step, at // 30)
        self.assertIsNone(totp.verify(secret, code, at=at, last_step=step))      # replay
        self.assertIsNone(totp.verify(secret, code, at=at + 120))                # поза вікном
        self.assertIsNone(totp.verify(secret, "12ab56", at=at))                  # не цифри


@override_settings(REQUIRE_STAFF_2FA=True)
class StaffTwoFactorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_user("boss", "boss@example.com", PASSWORD, is_staff=True)
        self.client.force_login(self.staff)

    def _enroll(self):
        self.client.get(reverse("twofa_setup"))
        secret = TOTPDevice.objects.get(user=self.staff).secret
        with mock.patch("accounts.totp.current_step", return_value=FIXED_STEP):
            code = totp.code_at(secret)
            resp = self.client.post(reverse("twofa_setup"), {"code": code})
        return secret, code, resp

    def test_staff_without_2fa_is_sent_to_setup(self):
        resp = self.client.get(reverse("staff_booking_list"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith(reverse("twofa_setup")))

    def test_setup_with_valid_code_unlocks_staff_area(self):
        _, _, resp = self._enroll()
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(TOTPDevice.objects.get(user=self.staff).confirmed)
        self.assertEqual(self.client.get(reverse("staff_booking_list")).status_code, 200)

    def test_wrong_code_does_not_unlock(self):
        self.client.get(reverse("twofa_setup"))
        resp = self.client.post(reverse("twofa_setup"), {"code": "000000"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(TOTPDevice.objects.get(user=self.staff).confirmed)
        self.assertEqual(self.client.get(reverse("staff_booking_list")).status_code, 302)

    def test_used_code_cannot_be_replayed_after_new_login(self):
        _, code, _ = self._enroll()
        self.client.logout()
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("staff_booking_list"))
        self.assertTrue(resp["Location"].startswith(reverse("twofa_verify")))
        with mock.patch("accounts.totp.current_step", return_value=FIXED_STEP):
            self.client.post(reverse("twofa_verify"), {"code": code})
        self.assertEqual(self.client.get(reverse("staff_booking_list")).status_code, 302)

    def test_too_many_wrong_codes_lock_out(self):
        self.client.get(reverse("twofa_setup"))
        for _ in range(6):
            self.client.post(reverse("twofa_setup"), {"code": "000000"})
        self.assertEqual(self.client.post(reverse("twofa_setup"), {"code": "000000"}).status_code, 429)

    def test_regular_user_is_not_affected(self):
        User.objects.create_user("anna", "anna@example.com", PASSWORD)
        self.client.logout()
        self.client.login(username="anna", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("my_bookings")).status_code, 200)


class AdminAllowlistTests(TestCase):
    @override_settings(ADMIN_ALLOWED_IPS=["10.0.0.0/8"])
    def test_foreign_ip_gets_404(self):
        self.assertEqual(self.client.get(reverse("admin:login"), REMOTE_ADDR="203.0.113.7").status_code, 404)

    @override_settings(ADMIN_ALLOWED_IPS=["10.0.0.0/8"])
    def test_allowed_ip_reaches_login(self):
        self.assertEqual(self.client.get(reverse("admin:login"), REMOTE_ADDR="10.1.2.3").status_code, 200)

    @override_settings(ADMIN_ALLOWED_IPS=[])
    def test_empty_allowlist_means_open(self):
        self.assertEqual(self.client.get(reverse("admin:login"), REMOTE_ADDR="203.0.113.7").status_code, 200)


class ThrottleTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_blocks_after_limit_and_sends_retry_after(self):
        @throttle("test-scope", 3, 60, as_json=True)
        def view(request):
            return HttpResponse("ok")

        rf = RequestFactory()
        for _ in range(3):
            self.assertEqual(view(rf.get("/")).status_code, 200)
        blocked = view(rf.get("/"))
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked)

    def test_plain_429_without_request(self):
        resp = too_many_requests("Занадто багато", retry_after=30)
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp["Retry-After"], "30")
