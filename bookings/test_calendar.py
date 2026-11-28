from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rooms.models import Room, RoomType

from .models import Booking


class RoomCalendarTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("anna", "anna@example.com", "pass12345-Long")
        rt = RoomType.objects.create(name="Переговорна")
        self.room = Room.objects.create(name="Alpha", room_type=rt, capacity=8, price_per_hour=Decimal("100"))
        self.base = timezone.now() + timedelta(days=3)

    def book(self, offset_days=0, hours=2):
        s = self.base + timedelta(days=offset_days)
        return Booking.objects.create(user=self.user, room=self.room, guest_name="Secret Guest", guest_email="g@x.com",
                                      start_datetime=s, end_datetime=s + timedelta(hours=hours))

    def test_room_page_embeds_calendar_for_this_room(self):
        resp = self.client.get(reverse("room_detail", args=[self.room.pk]))
        self.assertContains(resp, 'id="calendar"')
        self.assertContains(resp, f'data-room="{self.room.pk}"')
        self.assertContains(resp, 'data-selectable="1"')

    def test_inactive_room_calendar_is_not_selectable(self):
        self.room.is_active = False
        self.room.save()
        resp = self.client.get(reverse("room_detail", args=[self.room.pk]))
        self.assertContains(resp, 'data-selectable="0"')

    def test_booking_form_is_prefilled_from_calendar_selection(self):
        self.client.login(username="anna", password="pass12345-Long")
        resp = self.client.get(reverse("booking_create"), {
            "room": self.room.pk, "start": "2030-01-10T10:00:00+00:00", "end": "2030-01-10T12:00:00+00:00",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "2030-01-10T12:00")   # Київ узимку UTC+2
        self.assertContains(resp, "2030-01-10T14:00")

    def test_garbage_dates_are_ignored(self):
        self.client.login(username="anna", password="pass12345-Long")
        resp = self.client.get(reverse("booking_create"), {"start": "2030-13-45T99:99:99", "end": "x" * 500})
        self.assertEqual(resp.status_code, 200)

    def test_events_limited_to_requested_range(self):
        near, far = self.book(0), self.book(40)
        start = (self.base - timedelta(days=1)).isoformat()
        end = (self.base + timedelta(days=7)).isoformat()
        data = self.client.get(reverse("calendar_events"), {"start": start, "end": end, "room": self.room.pk}).json()
        self.assertEqual([e["id"] for e in data], [near.pk])
        self.assertNotIn(far.pk, [e["id"] for e in data])

    def test_public_events_do_not_expose_guest_data(self):
        self.book()
        body = self.client.get(reverse("calendar_events")).content.decode()
        self.assertNotIn("Secret Guest", body)
        self.assertNotIn("g@x.com", body)
