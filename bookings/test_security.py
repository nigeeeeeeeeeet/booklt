from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from rooms.models import Room, RoomType

from .models import Booking


class BookingHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("anna", "anna@example.com", "pass12345-Long")
        rt = RoomType.objects.create(name="Переговорна")
        self.room = Room.objects.create(name="Alpha", room_type=rt, capacity=8, price_per_hour=Decimal("100"))
        self.start = timezone.now() + timedelta(days=2)

    def make(self, offset=0, hours=2, **kw):
        s = self.start + timedelta(hours=offset)
        return Booking(user=self.user, room=self.room, guest_name="A", guest_email="a@a.com",
                       start_datetime=s, end_datetime=s + timedelta(hours=hours), **kw)

    def test_save_checked_rejects_overlap(self):
        self.make().save_checked()
        with self.assertRaises(ValidationError):
            self.make(offset=1).save_checked()
        self.assertEqual(Booking.objects.count(), 1)

    def test_double_submit_creates_single_booking(self):
        self.client.login(username="anna", password="pass12345-Long")
        local = timezone.localtime(self.start)
        data = {
            "guest_name": "Anna", "guest_email": "anna@example.com", "room": self.room.pk,
            "start_datetime": local.strftime("%Y-%m-%dT%H:%M"),
            "end_datetime": (local + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        }
        self.assertEqual(self.client.post(reverse("booking_create"), data).status_code, 302)
        self.assertEqual(self.client.post(reverse("booking_create"), data).status_code, 200)   # помилка форми, не дубль
        self.assertEqual(Booking.objects.count(), 1)

    def test_paid_booking_cannot_be_edited(self):
        b = self.make(is_paid=True)
        b.save()
        self.client.login(username="anna", password="pass12345-Long")
        resp = self.client.get(reverse("booking_edit", args=[b.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], reverse("my_bookings"))

    @override_settings(DEMO_PAYMENTS=False)
    def test_demo_payment_disabled_in_production_mode(self):
        b = self.make()
        b.save()
        self.client.login(username="anna", password="pass12345-Long")
        resp = self.client.post(reverse("booking_pay", args=[b.pk]))
        self.assertEqual(resp.status_code, 302)
        b.refresh_from_db()
        self.assertFalse(b.is_paid)

    def test_custom_404_page(self):
        resp = self.client.get("/no-such-page-xyz/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "Тут нічого немає", status_code=404)

    def test_security_headers_present(self):
        resp = self.client.get(reverse("room_list"))
        for header in ("Content-Security-Policy", "Permissions-Policy", "X-Content-Type-Options", "Cross-Origin-Resource-Policy"):
            self.assertIn(header, resp)
