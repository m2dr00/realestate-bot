# معماری AmlakBot

این سند ساختار داخلی، جریان پردازش، مدل امنیتی و تصمیم‌های فنی را توضیح می‌دهد.

---

## ۱. نمای کلی

```
Telegram
   │  updates (polling / webhook)
   ▼
bot.py ──► Application (PTB)
   │
   ├── handlers/__init__.py  (ترتیب ثبت)
   │      ├── Conversations: wizard, leadflow, search, lead note, owner flows, calc
   │      ├── Commands: /start /search /favorites /admin /add /leads /stats /owner /id
   │      └── CallbackQueryHandlers + fallback text
   │
   ├── handlers/*.py ──► services/*.py ──► Database (aiosqlite)
   │        │                │
   │        │                ├── properties (public/staff projections)
   │        │                ├── users (roles, block)
   │        │                ├── leads
   │        │                ├── media (file_id + disk mirror)
   │        │                ├── notify (staff alerts)
   │        │                ├── audit
   │        │                ├── config_store (runtime settings)
   │        │                └── stats
   │        │
   │        └── views.py / keyboards.py / texts.py / utils.py
   │
   └── bot_data: {"db": Database, "limiter": RateLimiter}
```

اصل طراحی: **هندلرها نازک، سرویس‌ها مسئول داده، ویوها مسئول رندر.**

---

## ۲. چرخهٔ حیات برنامه

### `post_init`

1. `Database(settings.db_path).connect()` → WAL، FK، schema.
2. `bot_data["db"] = db`، `bot_data["limiter"] = build_limiter()`.
3. برای هر `OWNER_IDS`: `users.ensure_owner`.
4. `config_store.load_all` → پرکردن کش تنظیمات.
5. اگر `SEED_DEMO` روشن باشد و DB خالی باشد، درج دادهٔ نمونه.
6. تنظیم دستورات فارسی: پیش‌فرض برای همه، لیست کامل برای `users.staff_ids`.
7. لاگ آماده‌بودن.

### `post_shutdown`

بستن اتصال SQLite.

### Polling vs Webhook

- پیش‌فرض: `run_polling(allowed_updates=Update.ALL_TYPES)`.
- اگر `WEBHOOK_URL` ست شود: `run_webhook` روی `0.0.0.0:WEBHOOK_PORT` با `WEBHOOK_PATH` و `secret_token`.

---

## ۳. لایهٔ امنیت

### ۳.۱ نقش‌ها

`users.role` یکی از `owner` / `admin` / `customer`.

- `is_staff`: نقش `owner` یا `admin` و `is_blocked = 0`.
- `is_owner`: نقش `owner` و `is_blocked = 0`.
- `staff_ids`: برای اعلان‌ها.

### ۳.۲ دکوراتورها

```python
@staff_required   # بررسی نقش در هر فراخوانی
@owner_required   # فقط سازنده
@rate_limited     # بلاک + حالت تعمیر + سقف نرخ
```

`rate_limited` قبل از اجرای هندلر:

1. اگر کاربر بلاک است → پیام/آلرت و توقف.
2. اگر نقش مدیریتی ندارد و حالت تعمیر روشن است → پیام تعمیر و توقف.
3. اگر سقف نرخ رد شده → پیام «کمی آرام‌تر» و توقف.

### ۳.۳ لیست سفید ستون‌ها

`services/properties.py`:

```python
PUBLIC_COLUMNS = (
    "id, code, deal_type, category, title, description, price, rent, area, land_area, "
    "rooms, floor, total_floors, year_built, has_parking, has_elevator, has_storage, "
    "has_balcony, has_furnished, city, region, neighborhood, approx_address, status, "
    "is_featured, views, created_at, updated_at"
)
```

`_select_columns(staff)` → `*` برای کارکنان، `PUBLIC_COLUMNS` برای مشتری.

نتیجه: حتی اگر یک هندلر اشتباهاً `staff=False` را فراموش کند، دادهٔ حساسی در ردیف نیست.

### ۳.۴ وضعیت‌های عمومی

`PUBLIC_STATUSES = ("active", "reserved")`.

- `get`/`get_by_code` برای مشتری، وضعیت‌های دیگر را `None` می‌کنند.
- `search` برای مشتری `status IN (...)`.
- `similar` فقط `active`/`reserved`.
- `list_favorites` فقط همین‌ها را می‌شمارد و برمی‌گرداند.

### ۳.۵ لاگ عملیات

`audit.record` هرگز استثنا را به کاربر منتقل نمی‌کند. اقدامات ثبت‌شده:

`property.create`, `property.update`, `property.delete`, `property.status`,
`property.featured`, `property.image_delete`, `property.images_clear`,
`lead.status`, `lead.note`, `admin.add`, `admin.remove`, `user.block`,
`broadcast`, `export.properties`, `settings.update`, `settings.maintenance`.

---

## ۴. مدل داده و دسترسی

### جدول‌ها

`users`, `properties`, `property_images`, `leads`, `favorites`, `audit_log`, `settings`.

### ایندکس‌ها

- `properties(status)`
- `properties(deal_type, status)`
- `properties(city, region)`
- `properties(price)`
- `properties(created_at DESC)`
- `property_images(property_id, sort_order)`
- `leads(status, created_at DESC)`
- `leads(property_id)`
- `audit_log(created_at DESC)`

### یکپارچگی

- `property_images.property_id` → `ON DELETE CASCADE`
- `favorites.property_id` → `ON DELETE CASCADE`
- `leads.property_id` → `ON DELETE SET NULL`
- `PRAGMA foreign_keys=ON`

### کد ملک

در `create` ابتدا کد موقت `TMP-...` درج می‌شود تا `lastrowid` به دست آید، سپس `code = f"RE-{id:04d}"` به‌روزرسانی می‌شود. این کار یکتایی و خوانایی را تضمین می‌کند.

---

## ۵. جریان درخواست (Request Lifecycle)

### Callback

1. `Update` به `Application` می‌رسد.
2. گروه ۰: اول ConversationHandlerها بررسی می‌شوند.
3. اگر هیچ مکالمه‌ای فعال/منطبق نبود، `CallbackQueryHandler`ها به ترتیب.
4. هندلر: `safe_answer` → خواندن DB → سرویس → `views.send_text`/`send_staff_property`/...
5. خطا: `error_handler` لاگ می‌کند، پیام عمومی می‌دهد و حداکثر هر ۲ دقیقه به سازنده اطلاع می‌دهد.

### پیام متنی

1. اگر مکالمهٔ فعال باشد، `MessageHandler` همان حالت.
2. وگرنه `unknown_text` منوی اصلی را می‌فرستد.

### ترتیب ثبت مهم است

`handlers.register` ابتدا مکالمه‌ها را اضافه می‌کند (`wizard`, `leadflow`, `search`, `lead_note`, `add_admin`, `broadcast`, `settings`, `calculator`) و سپس دستورات و callbackها. در PTB در هر group فقط اولین هندلر منطبق اجرا می‌شود.

---

## ۶. ویزارد داده‌محور

`app/wizard.py`:

```python
@dataclass
class Step:
    key: str
    kind: str          # text | int | price | year | phone | choice | multi | photos
    prompt: PromptFn
    label: str
    skippable: bool
    options: list[tuple[str, str]] | None
    parse: ParseFn | None
    should_ask: Callable[[dict], bool] | None
    hint: str
```

- `STEPS`: دیکشنری همهٔ فیلدها.
- `CREATE_ORDER`: ترتیب ثبت.
- `should_ask`: پرسیدن شرطی (مثلاً `rent` فقط برای اجاره، `land_area` فقط ویلا/باغ).
- `_next_index`: پرش از فیلدهای غیرقابل‌اعمال در رفت/برگشت.
- `_render_prompt`: نوار پیشرفت + راهنما.
- `_markup`: کیبورد مناسب نوع مرحله.
- `_show`/`_show_confirm`: ارسال/ویرایش پیام و ذخیرهٔ `prompt_id` برای حذف.
- `_commit_create`: اعتبارسنجی نهایی + `properties.create` + عکس‌ها + audit + اعلان.
- `_commit_single`: ویرایش یک فیلد.

افزودن فیلد جدید = یک `Step` + یک ورودی در `CREATE_ORDER` + (در صورت نیاز) ستون DB.

---

## ۷. عکس‌ها

`services/media.py`:

- `add_photos`: برای هر `file_id` یک ردیف؛ اگر `DOWNLOAD_MEDIA` روشن باشد، `bot.get_file` و `download_to_drive` در `media/<property_id>/`.
- `get_images`، `count_images`.
- `delete_image`، `delete_all_for_property` (فایل محلی + ردیف).

`views.send_album`:

- ۱ عکس → `send_photo`.
- چند عکس → `send_media_group` با `file_id`.
- اگر گروه شکست خورد → تلاش با فایل محلی.

---

## ۸. اعلان‌ها

`services/notify.py`:

- `safe_send`: ارسال HTML با `LinkPreviewOptions`، بدون بالا بردن استثنا.
- `notify_staff`: برای همهٔ `staff_ids`، با `exclude` اختیاری.
- `notify_owner`: فقط نقش `owner`.

اعلان‌ها:

- ملک جدید (به سایر کارکنان).
- درخواست جدید (به همهٔ کارکنان) با دکمه‌های کارت Lead.
- خطای مدیریت‌نشده (به سازنده، rate-limited).

---

## ۹. تنظیمات زنده

`services/config_store.py`:

- جدول `settings` + کش درون‌فرایندی.
- `DEFAULTS` از `.env`.
- `get`, `get_float`, `set`, `load_all`, `all_values` (ادغام پیش‌فرض‌ها).
- کلیدها: `agency_name`, `bot_name`, `support_username`, `default_city`,
  `deposit_to_rent_rate`, `welcome_note`, `maintenance`.

پنل سازنده با مکالمهٔ `owset:<key>` مقدار جدید می‌گیرد؛ `deposit_to_rent_rate` هم عدد خام و هم درصد را می‌پذیرد.

---

## ۱۰. فرمت‌ها و ورودی‌ها

`utils.py`:

- `normalize_digits`: فارسی/عربی → ASCII، حذف جداکننده‌ها.
- `parse_price`: «۲.۵ میلیارد»، «۸۵۰ میلیون»، «2 میلیارد و 300 میلیون»، «1,200,000,000»، «رایگان». اعداد خالی کوچک‌تر از ۱۰۰۰ به‌عنوان میلیون تفسیر می‌شوند.
- `parse_phone`: `09xxxxxxxxx`، `+98`، `0098`، `9xxxxxxxxx`؛ فقط موبایل.
- `parse_int`: «همکف» = ۰، «زیرزمین» = ۱-.
- `parse_year`: شمسی، تبدیل خودکار از میلادی.
- `format_price`: «۲ میلیارد و ۵۰۰ میلیون تومان».
- `public_location`: فقط `approx_address` یا `city + region`.
- جلالی: الگوریتم `jalaali-js`، آفست ثابت `+03:30`.

---

## ۱۱. کیبوردها و callbackها

`keyboards.py` تنها منبع ساخت دکمه‌هاست. قواعد:

- `callback_data` ASCII و < 64 بایت.
- شناسه‌ها عددی؛ کلیدها انگلیسی.
- صفحه‌بندی با `pagination(prefix, page, pages)` و دکمهٔ `noop` برای شمارهٔ صفحه.

namespaceها در `docs/PROMPT.md` فهرست شده‌اند. تست `tests/test_wiring.py` طول callbackها را بررسی می‌کند.

---

## ۱۲. خطاها و پایداری

- `app/errors.py`: `error_handler` سراسری.
  - `NetworkError`/`TimedOut` → فقط لاگ.
  - سایر خطاها → پیام عمومی + اعلان به سازنده (حداکثر هر ۱۲۰ ثانیه).
- `views.safe_answer`: پاسخ callback را در برابر query منقضی مقاوم می‌کند.
- `views.send_text`/`send_main_menu`: اگر ویرایش پیام ممکن نبود، پیام جدید می‌فرستند.
- `notify.safe_send`: خطای تلگرام را می‌بلعد و لاگ می‌کند.
- `audit.record`: خطای لاگ هرگز جریان کاربر را نمی‌شکند.
- Rate limiter حافظه را با سقف ۵۰۰۰ کاربر پاک‌سازی می‌کند.

---

## ۱۳. تست‌ها

| فایل | پوشش |
| --- | --- |
| `test_utils.py` | جلالی، قیمت، تلفن، ارقام، موقعیت عمومی، ماسک تلفن |
| `test_database.py` | پروجکشن عمومی، وضعیت‌ها، فیلتر/صفحه‌بندی، علاقه‌مندی، Lead، نقش‌ها، حذف آبشاری |
| `test_flows.py` | ویزارد کامل، عدم دسترسی غیرکارمند، ویرایش تک‌فیلدی، جریان بازدید |
| `test_texts.py` | عدم نشت محرمانه در کارت عمومی + حضور در کارت مدیریتی |
| `test_settings.py` | ادغام پیش‌فرض‌ها، کش، rate limiter |
| `test_wiring.py` | ساخت اپلیکیشن، ثبت هندلرها، طول callback |

اجرا:

```bash
pytest
```

---

## ۱۴. مقیاس‌پذیری

- SQLite + WAL برای یک آژانس و بار متوسط کافی است.
- یک اتصال مشترک، نوشتن‌ها را سریال می‌کند؛ خواندن‌ها موازی‌اند.
- برای بار سنگین‌تر:
  - مهاجرت به PostgreSQL (لایهٔ `Database` کوچک است).
  - جداکردن ارسال همگانی به صف/JobQueue.
  - کش نتایج جستجو.
  - ذخیرهٔ عکس‌ها در S3/آبجکت‌استوریج.

---

## ۱۵. تصمیم‌های ثبت‌شده (ADR خلاصه)

| تصمیم | دلیل |
| --- | --- |
| SQLite به‌جای Postgres | نصب صفر، بکاپ تک‌فایل، کافی برای یک آژانس |
| `file_id` + آینهٔ محلی | سرعت تلگرام + مقاومت در برابر حذف فایل |
| ویزارد داده‌محور | افزودن فیلد بدون کد جدید |
| لیست سفید ستون‌ها | امنیت ساختاری، نه انضباطی |
| جلالی درون‌پروژه | حذف وابستگی `tzdata` روی ویندوز |
| Polling پیش‌فرض | راه‌اندازی ساده؛ Webhook اختیاری |
| آفست ثابت تهران | ایران DST ندارد |
| Audit log | پاسخ‌گویی و ردیابی تغییرات حساس |
