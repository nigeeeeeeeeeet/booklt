"""Перевірка завантажених зображень кімнат: тип, розмір файлу, розміри,
і що це дійсно коректне зображення (а не перейменований виконуваний файл
чи «zip-бомба» у вигляді величезного PNG)."""
from django.core.exceptions import ValidationError

MAX_UPLOAD_SIZE = 5 * 1024 * 1024       # 5 MB
MAX_PIXELS = 24_000_000                 # ~24 МП, достатньо для фото кімнати
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_room_image(file):
    if file.size > MAX_UPLOAD_SIZE:
        raise ValidationError(f"Файл завеликий ({file.size // 1024} КБ). Максимум — {MAX_UPLOAD_SIZE // 1024 // 1024} МБ.")

    from PIL import Image

    try:
        file.seek(0)
        img = Image.open(file)
        img.verify()  # перевіряє цілісність без повного декодування
        file.seek(0)
        img = Image.open(file)  # verify() «спалює» файл, відкриваємо заново для читання формату/розмірів
        fmt = img.format
        width, height = img.size
    except Exception:
        raise ValidationError("Файл не є коректним зображенням.")
    finally:
        file.seek(0)

    if fmt not in ALLOWED_FORMATS:
        raise ValidationError("Дозволені формати: JPEG, PNG, WEBP.")
    if width * height > MAX_PIXELS:
        raise ValidationError("Зображення завелике за роздільною здатністю.")
