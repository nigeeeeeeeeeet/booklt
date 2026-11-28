#!/usr/bin/env bash
# Оновлює список IP-адрес Cloudflare для nginx (і, за бажанням, для ufw).
#
# Навіщо: бот, що дізнався справжню IP-адресу сервера, обходить Cloudflare (WAF, DDoS-захист) і б'є
# напряму. Цей скрипт робить так, що nginx відповідає лише на запити, які прийшли з мереж Cloudflare,
# а справжню IP відвідувача бере із заголовка CF-Connecting-IP (тільки від цих мереж — підробити не можна).
#
# Використання:
#   sudo deploy/update_cloudflare_ips.sh            # згенерувати конфіг і перезавантажити nginx
#   sudo deploy/update_cloudflare_ips.sh --ufw      # додатково додати allow-правила в ufw (80/443)
# Раз на тиждень — через cron/systemd timer (див. DEPLOY.md): діапазони Cloudflare зрідка змінюються.
#
# Змінні (для тестів): OUT=шлях, CF_SOURCE_DIR=каталог із ips-v4/ips-v6, NO_RELOAD=1
set -euo pipefail

OUT="${OUT:-/etc/nginx/conf.d/cloudflare-ips.conf}"
URL_BASE="https://www.cloudflare.com"
APPLY_UFW=0
[[ "${1:-}" == "--ufw" ]] && APPLY_UFW=1

fetch() {   # $1 = ips-v4 | ips-v6
  if [[ -n "${CF_SOURCE_DIR:-}" ]]; then cat "$CF_SOURCE_DIR/$1"; else curl -fsS --max-time 20 "$URL_BASE/$1"; fi
}

tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
v4="$(fetch ips-v4)"; v6="$(fetch ips-v6)"

# Пропускаємо лише рядки, схожі на CIDR: якщо відповідь підмінено/зіпсовано, сміття в конфіг не потрапить.
valid() { grep -E '^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}$|^[0-9a-fA-F:]+/[0-9]{1,3}$' || true; }
ranges="$( { printf '%s\n' "$v4"; printf '%s\n' "$v6"; } | tr -d '\r' | valid )"
count="$(printf '%s\n' "$ranges" | grep -c . || true)"
if (( count < 10 )); then echo "ПОМИЛКА: отримано лише $count діапазонів — схоже на збій, конфіг не змінено." >&2; exit 1; fi

{
  echo "# Згенеровано deploy/update_cloudflare_ips.sh $(date -u +%FT%TZ) — НЕ редагуйте вручну."
  echo "# \$is_cloudflare = 1, якщо з'єднання прийшло з мережі Cloudflare (до підміни real_ip)."
  echo 'geo $realip_remote_addr $is_cloudflare {'
  echo '    default 0;'
  printf '%s\n' "$ranges" | sed 's|^|    |; s|$| 1;|'
  echo '}'
  echo
  printf '%s\n' "$ranges" | sed 's|^|set_real_ip_from |; s|$|;|'
  echo 'real_ip_header CF-Connecting-IP;'
} > "$tmp"

install -d "$(dirname "$OUT")"
backup=""
[[ -f "$OUT" ]] && { backup="$(mktemp)"; cp "$OUT" "$backup"; }
install -m 0644 "$tmp" "$OUT"
echo "Записано $count діапазонів у $OUT"

if [[ "${NO_RELOAD:-0}" != "1" ]] && command -v nginx >/dev/null; then
  if nginx -t 2>/dev/null; then
    systemctl reload nginx && echo "nginx перезавантажено."
  else
    echo "nginx -t не пройшов — відновлюю попередній конфіг." >&2
    [[ -n "$backup" ]] && install -m 0644 "$backup" "$OUT" || rm -f "$OUT"
    exit 1
  fi
fi

if (( APPLY_UFW )); then
  command -v ufw >/dev/null || { echo "ufw не встановлено." >&2; exit 1; }
  while read -r r; do
    ufw allow proto tcp from "$r" to any port 80,443 comment 'cloudflare' >/dev/null
  done <<< "$ranges"
  echo "Правила ufw додано. Перевірте: ufw status. Пам'ятайте: SSH має бути дозволено окремо ДО ufw enable,"
  echo "а загальні правила 'allow 80/443 from anywhere' (якщо були) треба видалити — інакше обхід Cloudflare лишається."
fi
