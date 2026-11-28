from django.conf import settings
from django.db import models

from booking_project.fields import EncryptedCharField


class TOTPDevice(models.Model):
    """Пристрій двофакторної автентифікації (TOTP) для співробітника.

    Секрет зберігається зашифрованим (AES-256-GCM, як і персональні дані гостей),
    last_used_step не дозволяє повторно використати вже прийнятий код."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="totp_device")
    secret = EncryptedCharField("Секрет", max_length=64)
    confirmed = models.BooleanField("Підтверджено", default=False)
    last_used_step = models.BigIntegerField("Останній використаний крок", default=0)
    created_at = models.DateTimeField("Створено", auto_now_add=True)

    class Meta:
        verbose_name = "Пристрій 2FA"
        verbose_name_plural = "Пристрої 2FA"

    def __str__(self):
        return f"2FA · {self.user}"
