from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction

from booking_project.fields import EncryptedCharField, EncryptedEmailField
from rooms.models import Room


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Очікує підтвердження"
        CONFIRMED = "confirmed", "Підтверджено"
        CANCELLED = "cancelled", "Скасовано"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings", verbose_name="Користувач")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="bookings", verbose_name="Кімната")
    guest_name = EncryptedCharField("Ім'я", max_length=150)
    guest_email = EncryptedEmailField("Email", max_length=254)
    start_datetime = models.DateTimeField("Початок")
    end_datetime = models.DateTimeField("Завершення")
    status = models.CharField("Статус", max_length=10, choices=Status.choices, default=Status.PENDING)
    is_paid = models.BooleanField("Оплачено", default=False)
    total_price = models.DecimalField("Вартість", max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField("Створено", auto_now_add=True)

    class Meta:
        verbose_name = "Бронювання"
        verbose_name_plural = "Бронювання"
        ordering = ["-start_datetime"]
        indexes = [
            # Перевірка перетинів і вибірка для календаря фільтрують за кімнатою та періодом.
            models.Index(fields=["room", "start_datetime", "end_datetime"], name="booking_room_period_idx"),
        ]

    def __str__(self):
        return f"{self.room} · {self.start_datetime:%d.%m.%Y %H:%M}"

    @property
    def is_active(self):
        return self.status != self.Status.CANCELLED

    def overlapping(self):
        """Активні бронювання тієї ж кімнати, що перетинаються за часом."""
        qs = Booking.objects.filter(
            room=self.room,
            status__in=[self.Status.PENDING, self.Status.CONFIRMED],
            start_datetime__lt=self.end_datetime,
            end_datetime__gt=self.start_datetime,
        )
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        return qs

    def calculate_price(self):
        hours = Decimal((self.end_datetime - self.start_datetime).total_seconds()) / Decimal(3600)
        return (hours * self.room.price_per_hour).quantize(Decimal("0.01"))

    def clean(self):
        if not (self.room_id and self.start_datetime and self.end_datetime):
            return
        if self.end_datetime <= self.start_datetime:
            raise ValidationError("Дата завершення має бути пізніше за дату початку.")
        if self.status != self.Status.CANCELLED and self.overlapping().exists():
            raise ValidationError("На обраний період кімната вже заброньована.")

    def save_checked(self):
        """Зберігає бронювання, гарантуючи відсутність перетину навіть при одночасних запитах.

        Перевірка в clean() і сам запис — це два окремі кроки, між якими може вклинитися інший
        запит (гонка → подвійне бронювання). Тут рядок кімнати блокується (select_for_update,
        на SQLite роль виконує BEGIN IMMEDIATE), перетин перевіряється й запис робиться в одній транзакції."""
        with transaction.atomic():
            Room.objects.select_for_update().filter(pk=self.room_id).first()
            if self.status != self.Status.CANCELLED and self.overlapping().exists():
                raise ValidationError("На обраний період кімната вже заброньована.")
            self.save()

    def save(self, *args, **kwargs):
        if self.room_id and self.start_datetime and self.end_datetime:
            self.total_price = self.calculate_price()
        super().save(*args, **kwargs)
