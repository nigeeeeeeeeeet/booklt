from django.contrib import admin

from .models import Feature, Room, RoomType


@admin.register(RoomType)
class RoomTypeAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Feature)
class FeatureAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "room_type", "capacity", "price_per_hour", "is_active")
    list_filter = ("room_type", "is_active")
    search_fields = ("name", "description")
    filter_horizontal = ("features",)
