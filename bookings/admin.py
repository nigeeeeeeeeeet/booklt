from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("room", "guest_name", "user", "start_datetime", "end_datetime", "status", "is_paid", "total_price")
    list_filter = ("status", "is_paid", "room__room_type", "room")
    # guest_name/guest_email зберігаються зашифрованими — пошук LIKE по них неможливий.
    search_fields = ("room__name", "user__username")
    date_hierarchy = "start_datetime"
    readonly_fields = ("total_price", "created_at")
