# پرامپت مادر — ساخت ربات تلگرامی املاک با دادهٔ محرمانه

این سند «پرامپت مادر» پروژه است: اگر بخواهید همین محصول را از صفر بازسازی کنید، این متن را به یک مهندس/مدل بدهید. الزامات، مدل داده، جریان‌ها، قواعد امنیتی و معیارهای پذیرش در آن مشخص شده است.

---

## ۱. نقش و مأموریت

تو یک مهندس ارشد بک‌اند و ربات تلگرام هستی. مأموریت تو ساخت یک ربات تلگرامی **آمادهٔ تولید** برای یک آژانس املاک فارسی‌زبان است که:

- مشتری بتواند ملک‌ها را ببیند، جستجو کند، ذخیره کند و درخواست بازدید/مشاوره ثبت کند.
- مدیران بتوانند ملک ثبت و مدیریت کنند و درخواست‌ها را پیگیری کنند.
- **آدرس دقیق، نام مالک و تلفن مالک هرگز به مشتری نمایش داده نشود.**
- سازندهٔ ربات بتواند ادمین تعیین کند، تنظیمات را تغییر دهد و از داده‌ها بکاپ بگیرد.

خروجی باید کامل، قابل اجرا و قابل نگهداری باشد؛ نه یک نمونهٔ اولیه.

---

## ۲. ذی‌نفعان و نقش‌ها

| نقش | منبع | دسترسی |
| --- | --- | --- |
| `customer` | پیش‌فرض هر کاربر | مشاهدهٔ عمومی، جستجو، علاقه‌مندی، ثبت درخواست |
| `admin` | انتخاب سازنده | همهٔ امکانات مدیریتی به‌جز مدیریت ادمین‌ها/تنظیمات حساس |
| `owner` | `OWNER_IDS` در `.env` | همهٔ امکانات + پنل سازنده |

قواعد:

- نقش در جدول `users` ذخیره شود، نه در حافظه.
- `owner` از `.env` خوانده شود و در `post_init` تضمین شود.
- ادمین‌ها فقط توسط `owner` اضافه/حذف شوند.
- کاربر مسدود، حتی اگر نقش مدیریتی داشته باشد، دسترسی نداشته باشد.
- هیچ هندلر مدیریتی صرفاً به «نمایش ندادن دکمه» تکیه نکند؛ نقش را در خود هندلر بررسی کند.

---

## ۳. دامنهٔ محصول

### ۳.۱ مشتری

1. `/start` → منوی اصلی
2. مرور بر اساس نوع معامله → دسته → نتایج صفحه‌بندی‌شده
3. جستجوی پیشرفته: نوع معامله، دسته، شهر، سقف قیمت، تعداد اتاق، مرتب‌سازی
4. جستجوی متنی: کد، عنوان، محله، منطقه
5. کارت ملک: عکس‌ها، عنوان، کد، نوع، دسته، موقعیت حدودی، متراژ، اتاق، طبقه، سال ساخت، امکانات، قیمت، توضیحات، بازدید
6. علاقه‌مندی (افزودن/حذف/لیست)
7. ملک‌های مشابه
8. درخواست بازدید از یک ملک
9. درخواست مشاوره (بدون ملک)
10. ثبت درخواست ملک (نوع معامله، شهر/منطقه، بودجه، توضیحات، تلفن)
11. ماشین‌حساب ودیعه ↔ اجاره
12. اشتراک‌گذاری لینک عمومی ملک
13. «حساب من»: نقش، تلفن، تعداد علاقه‌مندی، آخرین درخواست‌ها

### ۳.۲ مدیر

1. پنل مدیریت
2. آمار
3. لیست املاک با فیلتر وضعیت + صفحه‌بندی
4. کارت کامل ملک (شامل محرمانه‌ها)
5. ثبت ملک با ویزارد
6. ویرایش تک‌فیلدی
7. تغییر وضعیت: فعال/رزرو/فروخته/اجاره‌داده/آرشیو
8. ویژه/عادی
9. حذف با تأیید
10. مدیریت عکس‌ها
11. پیش‌نمایش عمومی
12. لینک اشتراک
13. خروجی CSV (شامل محرمانه‌ها)
14. صندوق درخواست‌ها: فیلتر وضعیت، تغییر وضعیت، یادداشت

### ۳.۳ سازنده

1. پنل سازنده
2. لیست/افزودن/حذف ادمین
3. لیست کاربران + مسدود/رفع مسدودی
4. پیام همگانی با تأیید
5. بکاپ دیتابیس و ارسال فایل
6. لاگ عملیات
7. تنظیمات زنده: نام آژانس، پشتیبانی، شهر پیش‌فرض، نرخ تبدیل، یادداشت خوش‌آمد، حالت تعمیر
8. آمار کامل

---

## ۴. قواعد حریم خصوصی (غیرقابل مذاکره)

1. ستون‌های `exact_address`، `owner_name`، `owner_phone` و `created_by` هرگز در کوئری‌های عمومی `SELECT` نشوند.
2. یک لیست سفید `PUBLIC_COLUMNS` منبع واحد نمایش عمومی باشد.
3. کارت عمومی فقط از `approx_address` (یا `city + region`) استفاده کند.
4. کارت مدیریتی می‌تواند محرمانه‌ها را نشان دهد، اما فقط پس از `@staff_required`.
5. خروجی CSV فقط برای کارکنان.
6. ویزارد ثبت، «آدرس حدودی» برابر با «آدرس دقیق» را رد کند.
7. لاگ عملیات برای همهٔ تغییرات حساس نوشته شود.
8. توکن و آیدی‌ها فقط در `.env`؛ هیچ مقدار حساسی در کد نباشد.
9. فایل‌های `.env`، `data/` و `media/` در `.gitignore` باشند.
10. در متن‌های عمومی به مشتری گفته شود که آدرس دقیق پس از هماهنگی با مشاور اعلام می‌شود.

---

## ۵. مدل داده

### `users`

```sql
user_id INTEGER PRIMARY KEY,
username TEXT,
first_name TEXT,
last_name TEXT,
role TEXT NOT NULL DEFAULT 'customer',   -- owner | admin | customer
phone TEXT,
is_blocked INTEGER NOT NULL DEFAULT 0,
created_at TEXT NOT NULL,
last_seen TEXT
```

### `properties`

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
code TEXT NOT NULL UNIQUE,               -- RE-0001
deal_type TEXT NOT NULL,                 -- sale | rent | presale
category TEXT NOT NULL,                  -- apartment | villa | land | shop | office | warehouse | garden
title TEXT NOT NULL,
description TEXT NOT NULL DEFAULT '',
price INTEGER,                           -- قیمت کل یا ودیعه
rent INTEGER,                            -- اجارهٔ ماهیانه
area INTEGER,
land_area INTEGER,
rooms INTEGER,
floor INTEGER,
total_floors INTEGER,
year_built INTEGER,                      -- شمسی
has_parking INTEGER NOT NULL DEFAULT 0,
has_elevator INTEGER NOT NULL DEFAULT 0,
has_storage INTEGER NOT NULL DEFAULT 0,
has_balcony INTEGER NOT NULL DEFAULT 0,
has_furnished INTEGER NOT NULL DEFAULT 0,
city TEXT NOT NULL,
region TEXT NOT NULL,
neighborhood TEXT,
approx_address TEXT,                     -- عمومی
exact_address TEXT,                      -- محرمانه
owner_name TEXT,                         -- محرمانه
owner_phone TEXT,                        -- محرمانه
status TEXT NOT NULL DEFAULT 'active',   -- active | reserved | sold | rented | archived
is_featured INTEGER NOT NULL DEFAULT 0,
views INTEGER NOT NULL DEFAULT 0,
created_by INTEGER,
created_at TEXT NOT NULL,
updated_at TEXT NOT NULL
```

### `property_images`

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
file_id TEXT NOT NULL,
local_path TEXT,
sort_order INTEGER NOT NULL DEFAULT 0,
created_at TEXT NOT NULL
```

### `leads`

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
property_id INTEGER REFERENCES properties(id) ON DELETE SET NULL,
customer_user_id INTEGER,
name TEXT,
phone TEXT,
message TEXT,
lead_type TEXT NOT NULL DEFAULT 'inquiry', -- inquiry | visit | consult | request
status TEXT NOT NULL DEFAULT 'new',        -- new | contacted | done | closed
note TEXT,
created_at TEXT NOT NULL,
handled_by INTEGER,
handled_at TEXT
```

### `favorites`

```sql
user_id INTEGER NOT NULL,
property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
created_at TEXT NOT NULL,
PRIMARY KEY (user_id, property_id)
```

### `audit_log`

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
actor_id INTEGER,
action TEXT NOT NULL,
target TEXT,
details TEXT,
created_at TEXT NOT NULL
```

### `settings`

```sql
key TEXT PRIMARY KEY,
value TEXT NOT NULL
```

نکات:

- تاریخ‌ها ISO-8601 UTC با ثانیه.
- SQLite با `journal_mode=WAL`، `foreign_keys=ON`، `busy_timeout=5000`.
- یک اتصال مشترک async با قفل نوشتن.
- ایندکس روی وضعیت، نوع معامله، شهر/منطقه، قیمت، تاریخ، و عکس‌ها.

---

## ۶. جریان‌های کاربری

### ۶.۱ ویزارد ثبت ملک

- ورودی: `/add` یا دکمهٔ «ثبت ملک جدید».
- مراحل به ترتیب:
  `deal_type → category → title → description → city → region → neighborhood → approx_address → exact_address → area → land_area* → rooms* → floor* → total_floors* → year_built* → price → rent** → amenities → owner_name → owner_phone → photos`
- `*` فقط برای دسته‌های غیر از زمین/باغ.
- `**` فقط برای اجاره.
- فیلدهای اختیاری دکمهٔ «رد کردن» دارند.
- «مرحله قبل»، «انصراف» و نوار پیشرفت.
- در پایان: پیش‌نمایش با محرمانه‌ها (فقط برای کارکنان) + «ثبت نهایی» + «ویرایش فیلد».
- پس از ثبت: کد `RE-000X`، کارت مدیریتی، اعلان به سایر کارکنان.

### ۶.۲ ویرایش

- از کارت مدیریتی → «ویرایش» → انتخاب فیلد → یک سؤال → ذخیره.
- فیلد `amenities` به‌صورت چندانتخابی.
- امکان ویرایش محرمانه‌ها فقط برای کارکنان.

### ۶.۳ درخواست بازدید

1. مشتری روی «درخواست بازدید» یک ملک می‌زند.
2. نام → تلفن (با امکان استفاده از شمارهٔ قبلی) → توضیحات اختیاری.
3. ثبت Lead با `property_id` و `lead_type='visit'`.
4. ارسال کارت درخواست به همهٔ کارکنان با دکمه‌های پیگیری.
5. پیام تأیید با شمارهٔ پیگیری به مشتری.

### ۶.۴ درخواست مشاوره

نام → تلفن → موضوع مشاوره. Lead بدون ملک.

### ۶.۵ درخواست ملک

نوع معامله → شهر/منطقه → بودجه → توضیحات اختیاری → تلفن.

### ۶.۶ جستجو

- پنل فیلترها با دکمه‌های قابل‌تغییر.
- «نمایش نتایج» → لیست با صفحه‌بندی.
- «جستجوی متنی» → یک پیام → نتایج.
- فیلتر شهر با کلید پایدار و برچسب فارسی.
- فیلتر اتاق `4+`.
- مرتب‌سازی: جدیدترین، ارزان‌ترین، گران‌ترین.

### ۶.۷ علاقه‌مندی

- افزودن/حذف از کارت ملک.
- لیست فقط شامل ملک‌های `active`/`reserved`.
- شمارش صفحه‌بندی هم فقط همین‌ها را بشمارد.

### ۶.۸ ماشین‌حساب

- ودیعه → اجاره: `monthly = deposit × rate`
- اجاره → ودیعه: `deposit = monthly ÷ rate`
- نرخ از تنظیمات زنده، پیش‌فرض `0.03`.

### ۶.۹ پنل سازنده

- افزودن ادمین با آیدی عددی یا فوروارد.
- حذف ادمین (سازنده قابل حذف نیست).
- لیست کاربران + کارت + بلاک.
- پیام همگانی: دریافت پیام → تأیید → `copy_message` برای همه، با شمارش موفق/ناموفق.
- بکاپ: `VACUUM INTO`/`backup` → ارسال فایل.
- لاگ ۲۰ عملیات آخر.
- تنظیمات: هر کلید یک مکالمهٔ کوتاه.
- حالت تعمیر: فقط مشتریان را محدود کند.

---

## ۷. الزامات فنی

### پشته

- Python 3.11+ (تست‌شده روی 3.14.5)
- `python-telegram-bot[webhooks]==22.8`
- `aiosqlite`
- `python-dotenv`
- SQLite

### معماری

- نقطهٔ ورود `bot.py` با `ApplicationBuilder`.
- `post_init`: اتصال DB، تضمین owner، بارگذاری تنظیمات، دستورات فارسی، rate limiter.
- `post_shutdown`: بستن DB.
- Polling پیش‌فرض؛ Webhook با `WEBHOOK_URL`.
- همهٔ callback data ها ASCII و کمتر از ۶۴ بایت.
- namespaceها: `menu:`, `browse:`, `bcat:`, `sf:`, `pg:`, `pv:`, `fav:`, `unfav:`, `share:`, `sim:`, `back:list`, `lead:`, `lf:`, `calc:`, `wz:`, `ph:`, `ad:`, `al:`, `alp:`, `ap:`, `edm:`, `apst:`, `st:`, `ft:`, `del:`, `delyes:`, `imgs:`, `imgadd:`, `imgdel:`, `imgdelall:`, `ed:`, `lds:`, `ldp:`, `ld:`, `ldst:`, `ldnote:`, `ow:`, `owrm:`, `owu:`, `owusr:`, `owblk:`, `owset:`, `owbc:`, `noop`.
- همهٔ متن‌های کاربر با `html.escape` امن شوند.
- اعداد فارسی در نمایش، اعداد لاتین در ذخیره‌سازی.
- تاریخ شمسی بدون وابستگی `tzdata` (آفست ثابت +03:30).

### کیفیت

- `compileall` بدون خطا.
- تست‌های unit و integration با `pytest` و `pytest-asyncio`.
- لاگ چرخشی.
- هندلر خطای سراسری + اعلان به سازنده (حداکثر هر ۲ دقیقه).
- هیچ `print` در کد تولیدی.

---

## ۸. معیارهای پذیرش

1. یک کاربر عادی با `/start` منو را ببیند و هیچ دکمهٔ مدیریتی نداشته باشد.
2. تلاش مشتری برای فراخوانی دستی callbackهای مدیریتی با پیام «فقط برای مدیران» رد شود.
3. کارت عمومی ملک شامل آدرس دقیق، نام مالک یا تلفن مالک نباشد (تست خودکار).
4. کارت مدیریتی همان ملک شامل هر سه باشد.
5. ثبت کامل یک ملک با ویزارد، سپس مشاهدهٔ آن در لیست عمومی و لینک `start=prop_RE-000X`.
6. ویرایش یک فیلد از کارت مدیریتی، بدون نیاز به پرکردن دوبارهٔ فرم.
7. تغییر وضعیت به «فروخته» → ملک از لیست عمومی حذف شود ولی در پنل مدیریت بماند.
8. افزودن عکس، حذف عکس، حذف همه.
9. ثبت درخواست بازدید → Lead در پنل + اعلان کارکنان + پیام تأیید مشتری.
10. تغییر وضعیت Lead و ثبت یادداشت.
11. افزودن ادمین توسط سازنده → ادمین به پنل دسترسی داشته باشد.
12. بلاک کاربر → ربات به او پاسخ ندهد (به‌جز پیام بلاک).
13. خروجی CSV فقط برای کارکنان و شامل ستون‌های محرمانه.
14. بکاپ دیتابیس از پنل سازنده دانلود شود.
15. تست‌ها با `pytest` سبز باشند.
16. ربات با `python bot.py` و تنها با `.env` اجرا شود.

---

## ۹. خروجی‌های مورد انتظار

- کد کامل و ساختاریافته (نه تک‌فایل).
- `.env.example` با توضیح همهٔ کلیدها.
- `requirements.txt` و `requirements-dev.txt`.
- `README.md` فارسی با نصب، اجرا، امنیت و استقرار.
- `docs/ANALYSIS.md`، `docs/PROMPT.md`، `docs/ARCHITECTURE.md`، `docs/DEPLOY.md`.
- `Dockerfile` و `docker-compose.yml`.
- `run.bat` / `run.sh`.
- `scripts/seed_demo.py`.
- تست‌های `pytest`.
- فایل zip قابل دانلود.

---

## ۱۰. لحن و سبک

- رابط فارسی، محترمانه، کوتاه و روشن.
- اموجی کم و هدفمند.
- خطاها راهنما داشته باشند: «مثلاً ۲.۵ میلیارد».
- هیچ متن انگلیسی در رابط کاربری نباشد (به‌جز نام‌های فنی در لاگ).
- در متن‌های عمومی، حریم خصوصی شفاف توضیح داده شود.

---

## ۱۱. خارج از دامنه (نسخهٔ ۱)

- پرداخت آنلاین
- نقشه و مختصات
- چت زنده
- اسکرپینگ
- اپلیکیشن وب/موبایل
- چند زبان
- PostgreSQL

این موارد می‌توانند در نسخه‌های بعدی اضافه شوند، اما نباید معماری فعلی را پیچیده کنند.
