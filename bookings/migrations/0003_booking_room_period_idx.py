from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0002_alter_booking_guest_email_alter_booking_guest_name"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="booking",
            index=models.Index(fields=["room", "start_datetime", "end_datetime"], name="booking_room_period_idx"),
        ),
    ]
