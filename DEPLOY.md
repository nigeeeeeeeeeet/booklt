# Розгортання та захист BookIt

Стек: Django + gunicorn + nginx за Cloudflare. Нижче — що вже зроблено в коді, а що треба зробити на сервері й у Cloudflare.

## 1. Що закрито і де

| Вимога | Де реалізовано |
|---|---|
| HTTPS, HSTS, захищені куки | `settings.py` (`DJANGO_DEBUG=0`): редирект на HTTPS, HSTS, куки `__Host-` + Secure/HttpOnly; сертифікат — ваш (п. 3) |
| Заголовки безпеки (CSP з nonce, X-Frame-Options, COOP/CORP, nosniff, Permissions-Policy) | `booking_project/security.py` |
| Валідація й санітизація | форми Django, перевірка фото через Pillow (`rooms/validators.py`), ORM без сирого SQL, автоекранування шаблонів |
| CSRF / XSS | CSRF-middleware + токени, CSP без `unsafe-inline` для скриптів |
| Ліміти запитів | `@throttle` + анти-брутфорс входу/реєстрації/оплати/2FA; додатково nginx `limit_req` |
| Паролі | Argon2 (`argon2-cffi`), мінімум 10 символів |
| Секрети поза кодом | усе через змінні оточення (`deploy/.env.production.example`) |
| Шифрування персональних даних | AES-256-GCM для імені й email гостя та 2FA-секретів (`booking_project/crypto.py`) |
| 2FA для адмінки та панелі | `accounts/twofa.py` (TOTP, сумісний з Google Authenticator/Authy/1Password) |
| Обмеження адмінки за IP + нестандартний URL | `DJANGO_ADMIN_ALLOWED_IPS`, `DJANGO_ADMIN_URL` |
| Права на файли, заборона виконання в каталозі завантажень | п. 4 + `deploy/nginx/booking.conf` (медіа віддаються лише як зображення/octet-stream з nosniff і CSP sandbox). PHP тут немає — аналог «шеллу» неможливий, а підроблені файли відсікає валідатор |
| Трафік лише через Cloudflare | `deploy/update_cloudflare_ips.sh` + nginx + ufw (п. 3) |
| Ізоляція процесу | `deploy/systemd/booking.service` |

**Що Cloudflare дає, а код — ні:** WAF, DDoS-фільтрація, bot-захист. Підключення — у вашому акаунті Cloudflare (п. 3).

## 2. Підготовка сервера (Ubuntu/Debian)

```bash
sudo adduser --system --group --home /srv/booking booking
sudo apt install nginx python3-venv postgresql redis-server ufw      # postgres/redis за бажанням
sudo -u booking git clone <ваш репозиторій> /srv/booking             # або розпакуйте архів
cd /srv/booking && sudo -u booking python3 -m venv venv
sudo -u booking venv/bin/pip install -r requirements.txt "psycopg[binary]" redis   # останні два — якщо PostgreSQL/Redis
sudo -u booking mkdir -p data logs media staticfiles
sudo -u booking cp deploy/.env.production.example .env && sudo chmod 600 .env && sudo -u booking nano .env
```

Згенеруйте `DJANGO_SECRET_KEY` і `DJANGO_FIELD_KEY` командами з коментарів у `.env`. **Збережіть `DJANGO_FIELD_KEY` окремо від бази** (менеджер паролів): без нього зашифровані email/імена гостей не прочитати.

```bash
set -a; . ./.env; set +a
sudo -E -u booking venv/bin/python manage.py migrate
sudo -E -u booking venv/bin/python manage.py collectstatic --noinput
sudo -E -u booking venv/bin/python manage.py createsuperuser
sudo -E -u booking venv/bin/python manage.py check --deploy       # має бути без попереджень
sudo cp deploy/systemd/booking.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now booking
```

> Якщо лишаєтесь на SQLite — покладіть БД у `/srv/booking/data/` і змініть `NAME` у `settings.py`. Для публічного сайту краще PostgreSQL.

## 3. Cloudflare + «трафік лише через нього»

1. Додайте домен у Cloudflare, змініть NS у реєстратора, увімкніть проксі (помаранчева хмарка) на A/AAAA-записах.
2. **SSL/TLS → Full (strict)**. На сервері — Cloudflare Origin CA сертифікат (SSL/TLS → Origin Server → Create Certificate) у `/etc/ssl/cloudflare/origin.pem|key`. Увімкніть *Always Use HTTPS* і *Min TLS 1.2*.
3. **Security → WAF**: увімкніть Managed Rules, *Bot Fight Mode*, і правило Rate Limiting на `/accounts/login/*` та шлях адмінки.
4. На сервері:
   ```bash
   sudo deploy/update_cloudflare_ips.sh          # створить /etc/nginx/conf.d/cloudflare-ips.conf
   sudo cp deploy/nginx/booking.conf /etc/nginx/sites-available/ && sudo ln -s ../sites-available/booking.conf /etc/nginx/sites-enabled/
   # у booking.conf замініть example.com і CHANGE-ME-admin/ (має збігатися з DJANGO_ADMIN_URL)
   sudo nginx -t && sudo systemctl reload nginx
   ```
   Тепер nginx розриває з'єднання (444) з усіма, хто прийшов не з мереж Cloudflare, а справжню IP відвідувача бере з `CF-Connecting-IP`.
5. **Фаєрвол** (щоб нікому не було до чого стукатися напряму). **Спершу дозвольте SSH**, інакше відріжете себе:
   ```bash
   sudo ufw allow from <ваша_IP> to any port 22 proto tcp
   sudo deploy/update_cloudflare_ips.sh --ufw      # allow 80/443 лише з мереж Cloudflare
   sudo ufw default deny incoming && sudo ufw enable
   ```
6. Оновлення діапазонів раз на тиждень: `echo '0 4 * * 1 root /srv/booking/deploy/update_cloudflare_ips.sh' | sudo tee /etc/cron.d/cloudflare-ips`.
7. Необов'язково, але найсильніше: **Authenticated Origin Pulls** (mTLS) — розкоментуйте відповідні рядки в `booking.conf`.
8. Не «світіть» реальну IP: не відправляйте пошту з цього сервера напряму (заголовки листів її видають), не лишайте не-проксовані DNS-записи (`mail`, `ftp`, `direct`), після підключення Cloudflare змініть IP сервера, якщо вона вже «засвічена».

## 4. Права на файли

```bash
cd /srv/booking
sudo find . -path ./venv -prune -o -type d -exec chmod 755 {} \;
sudo find . -path ./venv -prune -o -type f -exec chmod 644 {} \;
sudo chmod 600 .env && sudo chmod 700 data logs && sudo chown -R booking:www-data media staticfiles && sudo chmod 770 media
```
Код належить `booking`, nginx читає `media`/`staticfiles` через групу `www-data`.

## 5. Перевірка після запуску

```bash
curl -I https://example.com | grep -i -E "strict-transport|content-security|x-frame|x-content-type"
curl -k -I https://<IP_СЕРВЕРА> --resolve example.com:443:<IP_СЕРВЕРА>   # напряму — має обірватися без відповіді
curl -I https://example.com/media/x.php                                  # 404
```
Зовнішні сканери: securityheaders.com, ssllabs.com/ssltest. Усередині проєкту: `python manage.py check --deploy`, `pip install pip-audit && pip-audit`.

## 6. Регулярно

- Після кожного оновлення коду запускайте `collectstatic --noinput`: статика має хеш у назві (`style.3f9c1a.css`), тож браузер одразу бере нову версію, а nginx кешує її надовго.
- Оновлюйте Django та залежності (`pip-audit` раз на тиждень), ОС — `unattended-upgrades`.
- Резервні копії БД + `DJANGO_FIELD_KEY` (окремо!). Перевіряйте, що відновлення працює.
- Дивіться `logs/security.log`: серії невдалих входів, `Throttled`, `2FA failed`.
- Загубив телефон з 2FA: `python manage.py reset_2fa <username>`.
- Перед підключенням реальних платежів встановіть `DJANGO_DEMO_PAYMENTS=0` (за замовчуванням на проді) і інтегруйте шлюз, який сам підтверджує оплату вебхуком, а не кліком клієнта.
