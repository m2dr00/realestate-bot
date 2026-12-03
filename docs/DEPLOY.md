# استقرار و عملیات

این سند سه مسیر استقرار (لوکال، VPS با systemd، Docker) و نکات عملیاتی را پوشش می‌دهد.

---

## ۱. پیش‌نیازها

- Python 3.11+ یا Docker
- دسترسی به تلگرام (برای polling نیازی به IP عمومی نیست)
- توکن ربات از `@BotFather`
- آیدی عددی سازنده

---

## ۲. استقرار لوکال (ویندوز / لینوکس)

```bash
python3 -m venv .venv
source .venv/bin/activate        # ویندوز: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# ویرایش .env
python bot.py
```

ویندوز: `run.bat` را اجرا کنید. بار اول `.venv` و `.env` ساخته می‌شوند.

### بررسی سلامت

- در کنسول: `Bot @your_bot is ready`.
- در تلگرام: `/start` → منو.
- `/id` → آیدی عددی؛ باید با `OWNER_IDS` یکی باشد.
- `/admin` → پنل مدیریت.

---

## ۳. استقرار روی VPS با systemd

### ۳.۱ آماده‌سازی سرور (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip sqlite3
sudo useradd --create-home --shell /bin/bash amlak
sudo mkdir -p /opt/realestate-bot
sudo chown -R amlak:amlak /opt/realestate-bot
```

کد را در `/opt/realestate-bot` قرار دهید (git clone یا scp/rsync).

```bash
sudo -u amlak bash
cd /opt/realestate-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
exit
```

### ۳.۲ سرویس systemd

`/etc/systemd/system/amlakbot.service`:

```ini
[Unit]
Description=AmlakBot Telegram real-estate assistant
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=amlak
Group=amlak
WorkingDirectory=/opt/realestate-bot
EnvironmentFile=/opt/realestate-bot/.env
ExecStart=/opt/realestate-bot/.venv/bin/python bot.py
Restart=always
RestartSec=5
TimeoutStopSec=20
# سخت‌سازی
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=/opt/realestate-bot/data /opt/realestate-bot/media

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now amlakbot
sudo systemctl status amlakbot
sudo journalctl -u amlakbot -f
```

---

## ۴. Docker

```bash
cp .env.example .env
# ویرایش .env
docker compose up -d --build
docker compose logs -f
```

- `./data` و `./media` روی میزبان mount می‌شوند.
- کاربر داخل کانتینر `bot` (UID 1000) است؛ مطمئن شوید میزبان اجازهٔ نوشتن بدهد:

```bash
sudo chown -R 1000:1000 data media
```

### به‌روزرسانی

```bash
git pull
docker compose up -d --build
```

### Webhook در Docker

در `.env`:

```dotenv
WEBHOOK_URL=https://bot.example.com
WEBHOOK_PATH=telegram
WEBHOOK_PORT=8080
WEBHOOK_SECRET=یک-رشته-تصادفی-بلند
```

در `docker-compose.yml` پورت را باز کنید:

```yaml
ports:
  - "8080:8080"
```

---

## ۵. Webhook با Nginx و TLS

Polling برای اکثر آژانس‌ها کافی است. Webhook زمانی مفید است که بخواهید تأخیر کمتری داشته باشید یا پشت پروکسی اجرا کنید.

### ۵.۱ تنظیم `.env`

```dotenv
WEBHOOK_URL=https://bot.example.com
WEBHOOK_PATH=telegram
WEBHOOK_PORT=8080
WEBHOOK_SECRET=یک-رشته-تصادفی-بلند
```

### ۵.۲ Nginx

```nginx
server {
    listen 80;
    server_name bot.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name bot.example.com;

    ssl_certificate     /etc/letsencrypt/live/bot.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/bot.example.com/privkey.pem;

    location /telegram {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
    }
}
```

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
sudo certbot --nginx -d bot.example.com
sudo nginx -t && sudo systemctl reload nginx
```

### ۵.۳ فایروال

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

پورت ۸۰۸۰ را از بیرون باز نکنید؛ فقط Nginx به آن دسترسی داشته باشد.

---

## ۶. پشتیبان‌گیری

### از داخل ربات

`/owner` → «بکاپ دیتابیس» → فایل `.db` به تلگرام سازنده ارسال می‌شود. این روش سریع و بدون توقف است.

### از سرور

```bash
# بکاپ سازگار با WAL
sqlite3 /opt/realestate-bot/data/amlak.db ".backup '/backup/amlak-$(date +%F).db'"
```

یا با توقف کوتاه:

```bash
sudo systemctl stop amlakbot
cp /opt/realestate-bot/data/amlak.db /backup/amlak-$(date +%F).db
sudo systemctl start amlakbot
```

### cron نمونه

```cron
0 3 * * * sqlite3 /opt/realestate-bot/data/amlak.db ".backup '/backup/amlak-$(date +\%F).db'" && find /backup -name 'amlak-*.db' -mtime +14 -delete
```

`media/` اختیاری است؛ چون `file_id` تلگرام معمولاً کافی است. برای آرشیو بلندمدت، آن را هم بکاپ بگیرید.

### بازیابی

```bash
sudo systemctl stop amlakbot
cp /backup/amlak-2026-12-01.db /opt/realestate-bot/data/amlak.db
sudo chown amlak:amlak /opt/realestate-bot/data/amlak.db
sudo systemctl start amlakbot
```

---

## ۷. به‌روزرسانی

```bash
cd /opt/realestate-bot
sudo systemctl stop amlakbot
# بکاپ
sqlite3 data/amlak.db ".backup '/backup/pre-update-$(date +%F).db'"

git pull
source .venv/bin/activate
pip install -r requirements.txt
python -m compileall -q app bot.py
pytest -q            # اگر dev deps نصب است

sudo systemctl start amlakbot
sudo systemctl status amlakbot
```

> اسکیمای دیتابیس فعلاً نسخهٔ ۱ است و مهاجرت خودکار ندارد. اگر ستون جدید اضافه کردید، یک اسکریپت مهاجرت بنویسید یا دیتابیس را بازسازی کنید.

---

## ۸. لاگ و پایش

- فایل: `data/bot.log` (چرخش ۲ مگابایت، ۳ نسخه).
- systemd: `journalctl -u amlakbot -f`.
- Docker: `docker compose logs -f`.
- خطاهای مدیریت‌نشده به سازنده در تلگرام ارسال می‌شوند (حداکثر هر ۲ دقیقه).

### نشانه‌های مشکل

| نشانه | بررسی |
| --- | --- |
| ربات پاسخ نمی‌دهد | `systemctl status`، توکن، اتصال شبکه |
| `Conflict: terminated by other getUpdates` | دو نمونهٔ polling همزمان؛ یکی را ببندید |
| `BOT_TOKEN is missing` | `.env` یا مسیر اجرا |
| دیتابیس قفل است | `busy_timeout`، بکاپ همزمان، دیسک پر |
| عکس ارسال نمی‌شود | `file_id` منقضی، `media/`، دسترسی دیسک |
| Webhook کار نمی‌کند | `WEBHOOK_URL`، Nginx، TLS، `secret_token` |

---

## ۹. چک‌لیست امنیتی

- [ ] `.env` فقط با دسترسی `600` و مالک کاربر سرویس.
- [ ] `.env`، `data/`، `media/` در گیت نیستند.
- [ ] توکن ربات در چت/اسکرین‌شات نیست.
- [ ] `OWNER_IDS` درست تنظیم شده و فقط افراد مورداعتماد owner هستند.
- [ ] ادمین‌ها بازبینی می‌شوند (`/owner` → ادمین‌ها).
- [ ] بکاپ‌ها رمزنگاری/دسترسی محدود دارند (حاوی دادهٔ محرمانه‌اند).
- [ ] SSH با کلید و غیرفعال‌کردن پسورد.
- [ ] فایروال فقط پورت‌های لازم.
- [ ] Nginx با TLS و `WEBHOOK_SECRET`.
- [ ] لاگ‌ها و دیسک پایش می‌شوند.
- [ ] حالت تعمیر برای به‌روزرسانی‌های طولانی.

---

## ۱۰. مقیاس و بهینه‌سازی

- برای یک آژانس، SQLite کافی است.
- اگر کاربران همزمان زیاد شدند:
  - ارسال همگانی را به صف منتقل کنید.
  - جستجوها را ایندکس/کش کنید.
  - به PostgreSQL مهاجرت کنید.
- عکس‌ها: `DOWNLOAD_MEDIA=false` اگر فضای دیسک محدود است؛ `file_id` کافی است.
- `PAGE_SIZE` را بین ۳ تا ۱۰ نگه دارید.

---

## ۱۱. بکاپ از داده‌های محرمانه

فایل دیتابیس شامل آدرس دقیق، نام و تلفن مالکان است. آن را:

- روی سرور با دسترسی محدود نگه دارید.
- در چت‌های عمومی یا ایمیل نفرستید.
- در صورت اشتراک با حسابدار/وکیل، از رمزنگاری استفاده کنید.
- در صورت حذف ملک، عکس‌های محلی هم پاک می‌شوند، اما بکاپ‌های قدیمی ممکن است هنوز داده داشته باشند؛ سیاست نگهداری تعریف کنید.
