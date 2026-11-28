import booking_project.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TOTPDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("secret", booking_project.fields.EncryptedCharField(max_length=64, verbose_name="Секрет")),
                ("confirmed", models.BooleanField(default=False, verbose_name="Підтверджено")),
                ("last_used_step", models.BigIntegerField(default=0, verbose_name="Останній використаний крок")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Створено")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="totp_device", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Пристрій 2FA",
                "verbose_name_plural": "Пристрої 2FA",
            },
        ),
    ]
