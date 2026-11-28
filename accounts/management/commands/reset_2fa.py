from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.models import TOTPDevice


class Command(BaseCommand):
    help = "Скидає 2FA користувача (якщо загублено телефон). При наступному вході він налаштує її заново."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            user = User.objects.get(**{User.USERNAME_FIELD: options["username"]})
        except User.DoesNotExist:
            raise CommandError("Користувача не знайдено.")
        deleted, _ = TOTPDevice.objects.filter(user=user).delete()
        self.stdout.write(self.style.SUCCESS(f"2FA для {user} скинуто." if deleted else f"У {user} 2FA не була налаштована."))
