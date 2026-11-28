from django.db import models

from .validators import validate_room_image


class RoomType(models.Model):
    name = models.CharField("Назва", max_length=100, unique=True)
    description = models.TextField("Опис", blank=True)

    class Meta:
        verbose_name = "Тип кімнати"
        verbose_name_plural = "Типи кімнат"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Feature(models.Model):
    name = models.CharField("Назва", max_length=100, unique=True)

    class Meta:
        verbose_name = "Особливість"
        verbose_name_plural = "Особливості"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Room(models.Model):
    name = models.CharField("Назва", max_length=150)
    room_type = models.ForeignKey(RoomType, on_delete=models.PROTECT, related_name="rooms", verbose_name="Тип")
    description = models.TextField("Опис", blank=True)
    capacity = models.PositiveIntegerField("Вмістимість")
    price_per_hour = models.DecimalField("Ціна за годину", max_digits=8, decimal_places=2)
    features = models.ManyToManyField(Feature, blank=True, related_name="rooms", verbose_name="Особливості")
    image = models.ImageField("Фото", upload_to="rooms/", blank=True, validators=[validate_room_image])
    is_active = models.BooleanField("Доступна для бронювання", default=True)

    class Meta:
        verbose_name = "Кімната"
        verbose_name_plural = "Кімнати"
        ordering = ["name"]

    def __str__(self):
        return self.name
