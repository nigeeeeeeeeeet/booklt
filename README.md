# BookIt — система бронювання (Django)

Веб-застосунок для бронювання кімнат/місць. Стек: Django 5, SQLite, Bootstrap 5, FullCalendar.

## Запуск
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations rooms bookings
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_rooms        # демо-кімнати та бронювання
python manage.py runserver
```
Сайт: http://127.0.0.1:8000/ · Адмінка: /admin/

Спочатку в адмінці (або в «Керування → Кімнати») створіть типи кімнат, особливості та кімнати.
Листи підтвердження виводяться в консоль (`console.EmailBackend`).

## Тести
```bash
python manage.py test
```
![Описание картинки](Снимок экрана 2026-11-28 094633.png)

## Структура
- `accounts` — реєстрація, логін, логаут (стандартний `User`)
- `rooms` — типи, особливості, кімнати, CRUD для персоналу
- `bookings` — бронювання, перевірка перетинів, календар, панель персоналу
- `static/css/style.css` — усі кастомні стилі

## Безпека

Проєкт містить такі захисні механізми (майже все на стандартному Django; додатково лише argon2-cffi, а qrcode — необов'язковий):

- **Заголовки захисту** (`booking_project/security.py`): Content-Security-Policy, Permissions-Policy, X-Content-Type-Options, X-Frame-Options (DENY), Cross-Origin-Opener-Policy.
- **CSRF** — стандартний Django CSRF middleware і токен у кожній формі; cookie сесії та CSRF позначені `HttpOnly`.
- **Rate limiting (анти-брутфорс)** на логін, реєстрацію та оплату — тимчасове блокування за IP після кількох невдалих спроб (`booking_project/security.py`, кеш `locmem`, легко замінити на Redis).
- **Логування безпекових подій** у `logs/security.log`: невдалі входи, блокування за rate limit, оплати.
- **Контроль доступу**: `@login_required` на приватних сторінках, `@staff_required` (повертає 403, а не мовчазний редирект) для персоналу, перевірка власника бронювання (чужі бронювання повертають 404, а не дані іншого користувача).
- **Завантаження файлів**: зображення кімнат перевіряються на розмір (до 5 МБ), дозволений формат (JPEG/PNG/WEBP) і цілісність через Pillow — захист від підробленого розширення файлу та «декомпресійних бомб».
- **Паролі**: мінімум 10 символів, перевірка на схожість із логіном/поширені паролі, хешування **Argon2** (старі PBKDF2-хеші автоматично оновлюються при наступному вході).
- **Ліміти на розмір запиту**: `DATA_UPLOAD_MAX_MEMORY_SIZE` / `FILE_UPLOAD_MAX_MEMORY_SIZE` — захист від надто великих тіл запиту.

### Додатковий захист (v2)

- **2FA (TOTP) для персоналу й адмінки** — `accounts/twofa.py`. На проді вмикається сама: співробітник без підтвердженого коду бачить лише сторінку налаштування/підтвердження. Секрет зберігається зашифрованим, код одноразовий (захист від replay), спроби обмежені. Загубили телефон: `python manage.py reset_2fa <username>`.
- **Адмінка лише з ваших IP** — `DJANGO_ADMIN_ALLOWED_IPS=1.2.3.4,10.0.0.0/8`; стороннім відповідає 404.
- **Двічі не забронюєш**: перевірка перетину й запис відбуваються в одній транзакції з блокуванням (`Booking.save_checked`).
- **Ліміти на кожен «дорогий» запит** (`@throttle`): створення/зміна бронювань, перевірка доступності, календар; гарні сторінки 429/403/404/500.
- **Оплачене бронювання не редагується**; демо-оплата на проді вимкнена (`DJANGO_DEMO_PAYMENTS=0`), щоб не можна було «оплатити» безкоштовно.
- **Куки `__Host-`** на проді, `upgrade-insecure-requests`, CORP, HSTS налаштовується через env.
- **Деплой-набір** у `deploy/`: nginx (лише трафік Cloudflare, ліміти, закриті службові файли й медіа), systemd-юніт з ізоляцією, скрипт оновлення IP Cloudflare. Покрокова інструкція — **DEPLOY.md**.

Тести: `python manage.py test` (нові: `accounts/tests.py`, `bookings/test_security.py`).

### Інтерфейс (v3)

- **Переходи без перезавантаження (PJAX)** — `static/js/transitions.js`. Панель-крапля та фон не перезавантажуються: при кліку крапля одразу пливе до нового пункту, а змінюється лише `<main>`. Адмінка, форми та нестандартні випадки відкриваються звичайним переходом. Посилання, які не треба перехоплювати, позначайте `data-no-pjax`.
- **Фон** — точкова мозаїка (`static/js/bg-mosaic.js`): створюється один раз і не перезавантажується між сторінками; сама знижує частоту кадрів або зупиняється на слабких пристроях, на паузі під час прокрутки.
- **Liquid Accordion** (блок «Часті запитання») — `static/js/liquid-accordion.js` + `static/css/liquid-accordion.css`. Розмітка: `<div data-liquid-accordion data-tone="dark" data-open="0"><div class="faq-item"><h3 class="faq-q">…</h3><div class="faq-a">…</div></div></div>`.
- **Панель**: `frontend/src/main.tsx` віддає `window.__liquidNav.sync(...)` для PJAX. Зібраний `static/navbar/liquid-navbar.js` змінено так само; після `npm run build` результат еквівалентний.

### Перед виходом у продакшн обов'язково

1. Повний чек-лист і конфіги — у **DEPLOY.md**. Задайте `DJANGO_DEBUG=0` і реальний `DJANGO_SECRET_KEY` (проєкт навмисно не запуститься з `DEBUG=0` і дефолтним ключем).
2. Вкажіть справжні `DJANGO_ALLOWED_HOSTS` і `DJANGO_CSRF_TRUSTED_ORIGINS` (з `https://`).
3. Розгортайте за HTTPS (`DJANGO_SSL_REDIRECT=1` робить це примусовим).
4. Перейдіть із SQLite на PostgreSQL (`DATABASES["default"]["ENGINE"]`), і налаштуйте резервне копіювання.
5. За бажанням змініть `DJANGO_ADMIN_URL`, щоб адмінка не стояла на передбачуваному `/admin/`.
6. Видаліть чи змініть пароль демо-користувача `demo`, якщо запускали `seed_rooms` на проді.
7. Тримайте Django та залежності з `requirements.txt` оновленими (`pip list --outdated`).

Rate limiting і логи — це засоби уповільнити й помітити атаку, а не повна заміна WAF чи моніторингу; для публічного продакшну розгляньте додатково reverse-proxy з власним rate limiting (nginx/Cloudflare) і регулярний `pip-audit`.
