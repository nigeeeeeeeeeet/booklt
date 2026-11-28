"""Створює демо-дані: типи, особливості, кімнати (з картинками), демо-бронювання.
Запуск:  python manage.py seed_rooms        (без бронювань: --no-bookings)"""
from datetime import datetime, time, timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.models import Booking
from rooms.models import Feature, Room, RoomType

TYPES = {
    "Конференц-зал": "Великі зали для конференцій і презентацій",
    "Переговорна": "Невеликі кімнати для зустрічей",
    "Коворкінг": "Відкритий простір для роботи",
    "Студія": "Креативний простір для зйомок і воркшопів",
}
FEATURES = ["Проєктор", "Wi-Fi", "Кондиціонер", "Фліпчарт", "Відеоконференція", "Кава-зона"]
ROOMS = [
    ("Зал «Київ»", "Конференц-зал", 40, 800, ["Проєктор", "Wi-Fi", "Кондиціонер", "Відеоконференція"], ((46, 90, 140), (14, 24, 48)),
     "Просторий зал із сценою та професійним звуком для конференцій і презентацій."),
    ("Аудиторія A", "Конференц-зал", 60, 900, ["Проєктор", "Wi-Fi", "Кондиціонер"], ((70, 70, 90), (18, 18, 30)),
     "Амфітеатр на 60 місць для лекцій і тренінгів."),
    ("Переговорна «Дніпро»", "Переговорна", 8, 350, ["Проєктор", "Wi-Fi", "Фліпчарт", "Відеоконференція"], ((60, 110, 100), (16, 34, 34)),
     "Затишна переговорна з великим екраном і маркерною дошкою."),
    ("Переговорна «Карпати»", "Переговорна", 6, 300, ["Wi-Fi", "Фліпчарт", "Кондиціонер"], ((120, 96, 70), (36, 26, 18)),
     "Невелика кімната для швидких зустрічей і інтерв'ю."),
    ("Open Space", "Коворкінг", 20, 150, ["Wi-Fi", "Кава-зона", "Кондиціонер"], ((130, 120, 96), (34, 32, 26)),
     "Світлий відкритий простір із зонами для роботи та відпочинку."),
    ("Студія «Лофт»", "Студія", 15, 500, ["Wi-Fi", "Кондиціонер", "Кава-зона"], ((140, 90, 80), (38, 22, 22)),
     "Лофт із великими вікнами та природним світлом — для зйомок і воркшопів."),
]


def make_image(colors, seats):
    from PIL import Image, ImageDraw, ImageFilter

    w, h = 800, 500
    img = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(img)
    top, bottom = colors
    for y in range(h):
        t = y / h
        px.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(3):  # вікна
        x = 70 + i * 240
        d.rounded_rectangle([x, 50, x + 200, 230], radius=10, fill=(255, 255, 255, 40), outline=(255, 255, 255, 90), width=2)
    d.rounded_rectangle([120, 320, 680, 372], radius=16, fill=(0, 0, 0, 80))  # стіл
    n = min(8, max(3, seats // 5 + 3))
    step = 560 / n
    for i in range(n):  # стільці
        x = 120 + i * step + step / 2 - 24
        d.rounded_rectangle([x, 392, x + 48, 440], radius=10, fill=(255, 255, 255, 70))
    img = img.filter(ImageFilter.GaussianBlur(0.7))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Створює демо-кімнати та бронювання"

    def add_arguments(self, parser):
        parser.add_argument("--no-bookings", action="store_true", help="не створювати демо-бронювання")

    def handle(self, *args, **opts):
        types = {n: RoomType.objects.get_or_create(name=n, defaults={"description": d})[0] for n, d in TYPES.items()}
        feats = {n: Feature.objects.get_or_create(name=n)[0] for n in FEATURES}
        rooms = []
        for name, tname, cap, price, fnames, colors, desc in ROOMS:
            room, created = Room.objects.get_or_create(
                name=name, defaults={"room_type": types[tname], "capacity": cap, "price_per_hour": price, "description": desc})
            if created or not room.image:
                room.image.save(f"{room.pk}.jpg", ContentFile(make_image(colors, cap)), save=True)
            room.features.set([feats[f] for f in fnames])
            rooms.append(room)
        self.stdout.write(self.style.SUCCESS(f"Кімнат: {len(rooms)}"))

        if opts["no_bookings"]:
            return
        demo, made = User.objects.get_or_create(username="demo", defaults={"email": "demo@example.com"})
        if made:
            demo.set_password("demo12345")
            demo.save()
        if Booking.objects.filter(user=demo).exists():
            return
        today = timezone.localdate()
        for i, offset in enumerate(range(-6, 6)):
            day = today + timedelta(days=offset)
            start = timezone.make_aware(datetime.combine(day, time(10 + i % 4, 0)))
            b = Booking(user=demo, room=rooms[i % len(rooms)], guest_name="Демо Користувач", guest_email="demo@example.com",
                        start_datetime=start, end_datetime=start + timedelta(hours=2 + i % 3),
                        status=Booking.Status.CONFIRMED if (offset < 0 or i % 2) else Booking.Status.PENDING,
                        is_paid=offset < 0)
            b.save()
        self.stdout.write(self.style.SUCCESS("Демо-бронювання створено (користувач demo / demo12345)"))
