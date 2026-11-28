from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rooms.models import Room, RoomType

from .models import Booking


class BookingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("anna", "anna@example.com", "pass12345")
        self.other = User.objects.create_user("ivan", "ivan@example.com", "pass12345")
        rt = RoomType.objects.create(name="Переговорна")
        self.room = Room.objects.create(name="Alpha", room_type=rt, capacity=8, price_per_hour=Decimal("100"))
        self.start = timezone.now() + timedelta(days=1)

    def make(self, start_offset=0, hours=2, **kw):
        s = self.start + timedelta(hours=start_offset)
        return Booking(user=self.user, room=self.room, guest_name="A", guest_email="a@a.com",
                       start_datetime=s, end_datetime=s + timedelta(hours=hours), **kw)

    def test_price_calculated(self):
        b = self.make(hours=3)
        b.save()
        self.assertEqual(b.total_price, Decimal("300.00"))

    def test_end_before_start_invalid(self):
        b = self.make(hours=-1)
        with self.assertRaises(ValidationError):
            b.full_clean()

    def test_overlap_rejected(self):
        self.make().save()
        with self.assertRaises(ValidationError):
            self.make(start_offset=1).full_clean()

    def test_adjacent_allowed(self):
        self.make().save()
        self.make(start_offset=2).full_clean()

    def test_cancelled_does_not_block(self):
        self.make(status=Booking.Status.CANCELLED).save()
        self.make().full_clean()

    def test_login_required(self):
        resp = self.client.get(reverse("booking_create"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("login"), resp["Location"])

    def test_cannot_edit_foreign_booking(self):
        b = self.make()
        b.save()
        self.client.login(username="ivan", password="pass12345")
        self.assertEqual(self.client.get(reverse("booking_edit", args=[b.pk])).status_code, 404)

    def test_staff_area_forbidden_for_user(self):
        self.client.login(username="anna", password="pass12345")
        resp = self.client.get(reverse("staff_booking_list"))
        self.assertEqual(resp.status_code, 403)

    def test_guest_pii_encrypted_at_rest(self):
        from django.db import connection

        b = self.make()
        b.save()
        with connection.cursor() as cur:
            cur.execute("SELECT guest_name, guest_email FROM bookings_booking WHERE id = %s", [b.pk])
            raw_name, raw_email = cur.fetchone()
        self.assertTrue(raw_name.startswith("enc1:"))
        self.assertTrue(raw_email.startswith("enc1:"))
        self.assertNotIn("a@a.com", raw_email)
        fresh = Booking.objects.get(pk=b.pk)
        self.assertEqual(fresh.guest_name, "A")
        self.assertEqual(fresh.guest_email, "a@a.com")
