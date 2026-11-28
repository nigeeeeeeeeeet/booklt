import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

if not DEBUG and SECRET_KEY == "dev-insecure-key-change-me":
    # Запобіжник: не дати випадково піти в продакшн зі слабким дефолтним ключем.
    raise RuntimeError(
        "DJANGO_SECRET_KEY не встановлено, а DEBUG=False. "
        "Згенеруйте ключ (python -c \"import secrets; print(secrets.token_urlsafe(64))\") "
        "і покладіть його в змінну середовища DJANGO_SECRET_KEY."
    )

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "rooms",
    "bookings",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Заголовки захисту одразу після SecurityMiddleware: тоді CSP/COOP/CORP є і на відповідях,
    # які обірвали наступні middleware (403 CSRF, 404 адмінки тощо).
    "booking_project.security.SecurityHeadersMiddleware",
    # Адмінка видима лише з дозволених IP (якщо DJANGO_ADMIN_ALLOWED_IPS задано) — інакше 404.
    "booking_project.security.AdminIPAllowlistMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Персонал без пройденого TOTP-2FA далі сторінки підтвердження не потрапляє.
    "accounts.twofa.StaffTwoFactorMiddleware",
]

ROOT_URLCONF = "booking_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "booking_project.wsgi.application"

# SQLite для розробки. Для PostgreSQL замініть ENGINE на django.db.backends.postgresql
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        # IMMEDIATE: транзакція одразу бере блокування запису, тож перевірка перетину бронювань
        # і сам запис не можуть «розминутися» між двома одночасними запитами (потрібен Django 5.1+).
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20},
    }
}

if os.environ.get("DJANGO_DB_ENGINE", "").lower() in ("postgres", "postgresql"):
    # Продакшн: pip install "psycopg[binary]" і змінні DJANGO_DB_* (див. deploy/.env.production.example).
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DJANGO_DB_NAME", "booking"),
            "USER": os.environ.get("DJANGO_DB_USER", "booking"),
            "PASSWORD": os.environ.get("DJANGO_DB_PASSWORD", ""),
            "HOST": os.environ.get("DJANGO_DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DJANGO_DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"sslmode": os.environ.get("DJANGO_DB_SSLMODE", "prefer")},
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Django за замовчуванням хешує паролі PBKDF2 (повільний, стійкий до brute force).
# Явно лишаємо цей перелік, щоб хтось випадково не поставив MD5PasswordHasher вище.
# Основний хешер — Argon2 (переможець PHC, стійкий до GPU-підбору). PBKDF2 лишається у списку,
# щоб старі паролі продовжували працювати: Django сам перехешує їх в Argon2 при наступному вході.
# Якщо argon2-cffi не встановлено — тихо працюємо на PBKDF2 (pip install -r requirements.txt виправить).
try:
    import argon2  # noqa: F401
    _PRIMARY_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
except ImportError:
    _PRIMARY_HASHERS = []
PASSWORD_HASHERS = _PRIMARY_HASHERS + [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

LANGUAGE_CODE = "uk"
TIME_ZONE = "Europe/Kyiv"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"   # python manage.py collectstatic → віддає nginx
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
        else "booking_project.storage.RelaxedManifestStaticFilesStorage",
    },
}
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "room_list"
LOGOUT_REDIRECT_URL = "room_list"

# ---------------------------------------------------------------------------
# Безпека сесій і кук
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True          # JS не може прочитати куку сесії (захист від XSS-крадіжки сесії)
SESSION_COOKIE_SAMESITE = "Lax"         # базовий захист від CSRF на рівні браузера
SESSION_COOKIE_AGE = 60 * 60 * 12       # 12 годин неактивності — потім сесія помирає
SESSION_SAVE_EVERY_REQUEST = True       # ковзне вікно: активність продовжує сесію
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
CSRF_COOKIE_HTTPONLY = True             # форми передають токен прихованим полем, JS читати куку не повинен
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"                # заборона вбудовувати сайт в <iframe> (clickjacking)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# Ключ шифрування персональних даних у БД (booking_project/crypto.py).
# Якщо порожній — виводиться з SECRET_KEY; у проді задайте окремий DJANGO_FIELD_KEY,
# інакше ротація SECRET_KEY зробить наявні бронювання нечитабельними.
FIELD_ENCRYPTION_KEY = os.environ.get("DJANGO_FIELD_KEY", "")

# X-Forwarded-For поважається лише від цих адрес (захист від підробки заголовка).
# Локально TLS-прокси run_https.py ходить з 127.0.0.1, тож у dev він довірений.
TRUSTED_PROXIES = tuple(
    p.strip() for p in os.environ.get("DJANGO_TRUSTED_PROXIES", "127.0.0.1,::1" if DEBUG else "").split(",") if p.strip()
)

if DEBUG:
    # Локальні origin'и для CSRF, включно з HTTPS-проксі run_https.py (:8443).
    CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(CSRF_TRUSTED_ORIGINS + [
        "http://127.0.0.1:8000", "http://localhost:8000",
        "https://127.0.0.1:8443", "https://localhost:8443",
    ]))

if os.environ.get("DJANGO_BEHIND_PROXY") == "1":
    # Довіряти X-Forwarded-Proto лише коли сайт реально стоїть за TLS-термінатором.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if not DEBUG:
    # Вмикається лише на проді (за DJANGO_DEBUG=0), щоб локальна розробка по http:// не ламалась.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Префікс __Host- змушує браузер приймати куку лише по HTTPS, без Domain і з Path=/ —
    # піддомен або http-сторінка не зможуть підмінити сесію/CSRF-токен.
    SESSION_COOKIE_NAME = "__Host-sessionid"
    CSRF_COOKIE_NAME = "__Host-csrftoken"
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "1") == "1"
    # HSTS: стартуємо з 30 днів. Коли HTTPS стабільно працює тиждень-два — задайте
    # DJANGO_HSTS_SECONDS=31536000. Preload вмикайте лише свідомо: відкотити його майже неможливо.
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", 60 * 60 * 24 * 30))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get("DJANGO_HSTS_SUBDOMAINS", "1") == "1"
    SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_HSTS_PRELOAD", "0") == "1"

# Ліміти на розмір запиту й завантажуваних файлів (захист від DoS величезними тілами запитів).
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024   # 5 MB на всі поля форми разом
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

# Кеш для rate limiting (booking_project/security.py). У проді можна замінити на Redis,
# достатньо змінити BACKEND/LOCATION — решта коду цього не помітить.
# УВАГА: locmem — окрема пам'ять у кожного воркера gunicorn, тож ліміти «розмазуються» між ними.
# На проді задайте DJANGO_REDIS_URL (redis://...) або DJANGO_DB_CACHE=1 (+ manage.py createcachetable).
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "booking-ratelimit"}}
if os.environ.get("DJANGO_REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["DJANGO_REDIS_URL"]}}
elif os.environ.get("DJANGO_DB_CACHE") == "1":
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "django_cache_table"}}

# Адмінку можна винести з передбачуваного /admin/, якщо задати DJANGO_ADMIN_URL.
ADMIN_URL = os.environ.get("DJANGO_ADMIN_URL", "admin/").lstrip("/")
if not ADMIN_URL.endswith("/"):
    ADMIN_URL += "/"

# Адмінку можна відкрити лише з цих IP/підмереж (через кому, CIDR підтримується).
# Порожньо = без обмеження. Чужі IP отримують 404, ніби адмінки не існує.
ADMIN_ALLOWED_IPS = [ip.strip() for ip in os.environ.get("DJANGO_ADMIN_ALLOWED_IPS", "").split(",") if ip.strip()]

# Обов'язкова двофакторна автентифікація (TOTP) для персоналу та адмінки.
# На проді вмикається за замовчуванням; у розробці (DEBUG=1) вимкнена, щоб не заважати.
REQUIRE_STAFF_2FA = os.environ.get("DJANGO_REQUIRE_STAFF_2FA", "0" if DEBUG else "1") == "1"
TWOFA_ISSUER = os.environ.get("DJANGO_TWOFA_ISSUER", "BookIt")

# Демо-оплата просто ставить «оплачено» без реального списання. На проді вона вимкнена,
# щоб ніхто не міг «оплатити» бронювання безкоштовно, доки не підключено платіжний шлюз.
DEMO_PAYMENTS = os.environ.get("DJANGO_DEMO_PAYMENTS", "1" if DEBUG else "0") == "1"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        "security_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "security.log",
            "maxBytes": 1024 * 1024,
            "backupCount": 3,
            "formatter": "plain",
        },
    },
    "loggers": {
        "security": {"handlers": ["console", "security_file"], "level": "INFO", "propagate": False},
        "django.security": {"handlers": ["console", "security_file"], "level": "WARNING", "propagate": False},
    },
}

# Листи виводяться в консоль (для розробки)
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "booking@example.com"
