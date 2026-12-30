[English](README.md) | **فارسی**

# CartPilot — دستیار هوشمند فروش در تلگرام

**CartPilot** یک ربات فروشگاهی هوشمند برای تلگرام است که با معماری ماژولار یکپارچه (Modular Monolith) و فناوری‌های **Python 3.12+**، **FastAPI**، **SQLAlchemy 2.0 (async)**، **Alembic**، **PostgreSQL 16**، **aiogram 3.x**، **LangGraph** و **LiteLLM** (با پشتیبانی از OpenRouter و APIهای سازگار با OpenAI) پیاده‌سازی شده است.

مشتریان می‌توانند از طریق گفتگوی طبیعی در تلگرام محصولات را جست‌وجو کنند، با دکمه‌های شیشه‌ای در دسته‌ها و محصولات بگردند، سفارش ثبت کنند، رسید پرداخت (عکس، PDF یا متن) ارسال کنند، سفارش‌های خود را پیگیری کنند و در صورت نیاز به پشتیبانی انسانی متصل شوند. مدیران و مالک فروشگاه نیز تمام عملیات مدیریتی (مدیریت دسته‌بندی، ویژگی‌ها، محصولات، موجودی، ورود/خروج دسته‌ای CSV، سفارش‌ها، تأیید پرداخت، تیکت‌ها، گزارش فروش و اطلاعات کارت فروشگاه) را از طریق همان ربات انجام می‌دهند.

> **اصل کلیدی طراحی:** مدل زبانی (LLM) صرفاً مدیریت گفتگو و انتخاب ابزار را بر عهده دارد؛ **تمام** احراز هویت، کنترل دسترسی (RBAC)، قیمت‌گذاری، کسر موجودی، تغییر وضعیت سفارش، تأیید/رد پرداخت، مدیریت نقش‌ها و گزارش‌های فروش به‌صورت قطعی در بک‌اند انجام می‌شوند.

---

## امکانات اصلی

- **احراز هویت بر اساس شناسه عددی تلگرام** — نقش‌های `owner`، `admin`، `support` و `customer`. ثبت‌نام خودکار مشتری در اولین پیام و ایجاد خودکار حساب مالک با `OWNER_TELEGRAM_ID`. نام کاربری (username) هرگز معیار احراز هویت نیست.
- **کاتالوگ پویا و سلسله‌مراتبی** — دسته‌بندی‌های چندسطحی، ویژگی‌های قابل تعریف برای هر دسته (`string`، `integer`، `decimal`، `boolean`، واحد اندازه‌گیری، مقادیر مجاز، الزامی و قابل فیلتر بودن)، رسانه محصول، بایگانی نرم و به‌روزرسانی موجودی ایمن با قفل `FOR UPDATE`.
- **درخت کامل دسته‌بندی و جست‌وجوی فارسی** — ابزار `get_categories` به‌صورت پیش‌فرض کل درخت دسته‌ها را همراه با مسیر (`path`) برمی‌گرداند و جست‌وجوی کلمه کلیدی، نیم‌فاصله فارسی (`\u200c`) و حروف عربی `ي`/`ك` را یکسان‌سازی می‌کند.
- **رابط کاربری شیشه‌ای (Inline Keyboards)** — لیست صفحه‌بندی‌شده محصولات (۱۰ محصول در هر صفحه)، پیمایش دسته‌ها همراه با دکمه «نمایش همه محصولات این بخش»، کارت جزئیات محصول و دکمه «سفارش این محصول» متصل به وضعیت LangGraph.
- **ایجنت‌های مشتری و ادمین با LangGraph** — دو ایجنت مجزا با فیلتر دقیق ابزارها بر اساس نقش کاربر و ذخیره پایدار تاریخچه مکالمه در PostgreSQL (`langgraph-checkpoint-postgres` + `psycopg[binary]` با بازگشت خودکار به `MemorySaver` در محیط توسعه/تست).
- **سفارش و تأیید دستی پرداخت** — دریافت قیمت فقط از دیتابیس، کسر تراکنشی موجودی، ثبت اسنپ‌شات قیمت/نام/آدرس، جلوگیری از ثبت تکراری (idempotency)، پشتیبانی از رسید عکس/PDF/متن دقیق (verbatim)، تشخیص رسیدهای بدون دستور `/pay` با دکمه تأیید و دکمه‌های **تأیید / رد پرداخت** فقط برای مدیران مجاز.
- **ورود و خروجی دسته‌ای CSV** — پشتیبانی از UTF-8-SIG برای دسته‌بندی‌ها، ویژگی‌ها و محصولات، گزارش خطا به تفکیک هر ردیف، قالب‌بندی ساده قیمت‌ها (بدون نماد علمی)، دکمه‌های آماده‌سازی آپلود و تشخیص خودکار جدول از روی سرستون‌ها. دیتاست نمونه فروشگاه تکنولوژی فارسی نیز در `data/seed/` قرار دارد.
- **پشتیبانی انسانی و تیکتینگ** — ارجاع درخواست به انسان با ابزار `ask_human`، ارسال کارت تماس قابل کلیک مشتری (`tg://user?id=...`) برای پشتیبانی و مدیریت وضعیت با دکمه‌های **واگذاری / حل‌شده**.
- **متمرکزسازی تمام پیام‌های ثابت** — تمام متن‌های ثابت ربات و برچسب دکمه‌ها در یک فایل واحد ([`app/bot/messages.py`](app/bot/messages.py)) نگهداری می‌شوند و در حال حاضر به فارسی ترجمه شده‌اند.
- **حالت توسعه‌دهنده مخصوص مالک (`/dev` و `/dadev`)** — با فعال‌سازی آن، هر گره گراف LangGraph (`agent` / `tools`) یک پیام ردیابی زنده جداگانه شامل زمان اجرا، تصمیم، ورودی/خروجی ابزار و تغییرات وضعیت ارسال می‌کند.

---

## ساختار پروژه

```text
app/
├── main.py                  # چرخه حیات FastAPI (لاگ، دیتابیس، مالک اولیه، چک‌پوینتر، polling/webhook)
├── api/
│   ├── dependencies/        # تزریق نشست دیتابیس
│   └── routes/              # /health، /ready، /telegram/webhook
├── bot/
│   ├── factory.py           # پیکربندی Dispatcher (ثبت AuthMiddleware به‌صورت outer_middleware)
│   ├── polling.py           # اجرای مستقل ربات در حالت polling
│   ├── chat_mode.py         # حالت گفتگوی ادمین/مشتری (/mode) و حالت توسعه‌دهنده (/dev، /dadev)
│   ├── formatting.py        # تبدیل Markdown به HTML سازگار با تلگرام (پشتیبانی از جداول فارسی/RTL)
│   ├── messages.py          # فایل مرکزی تمام پیام‌های ثابت و متن دکمه‌ها
│   ├── filters/             # فیلترهای نقش و دسترسی
│   ├── middlewares/         # AuthMiddleware (بارگذاری هویت از دیتابیس و تزریق سرویس‌ها)
│   ├── keyboards/           # کیبوردهای شیشه‌ای (مرور، صفحه‌بندی، پرداخت، تیکت، CSV)
│   └── handlers/            # هندلرهای دستورات، کال‌بک‌ها، فایل‌ها و چت طبیعی
├── agents/
│   ├── customer/            # ایجنت LangGraph مشتری
│   ├── admin/               # ایجنت LangGraph ادمین (فیلترشده بر اساس دسترسی)
│   ├── prompts/             # پرامپت‌های سیستمی فشرده
│   ├── state/               # ساختار وضعیت و چک‌پوینتر PostgreSQL/Memory
│   └── trace.py             # مدل و قالب‌بندی HTML پیام‌های ردیابی زنده
├── tools/
│   ├── customer/            # اسکیما و اجراکننده ابزارهای مشتری
│   └── admin/               # اسکیما و اجراکننده ابزارهای ادمین
├── services/                # منطق کسب‌وکار قطعی
├── repositories/            # دسترسی غیرهمزمان به دیتابیس با SQLAlchemy
├── models/                  # مدل‌های ORM، enumها و انتقال وضعیت سفارش
├── schemas/                 # اسکیماهای اعتبارسنجی Pydantic v2
├── core/                    # تنظیمات، لاگ، خطاها و ماتریس دسترسی‌ها
└── database/                # موتور async، session factory و Base
migrations/                  # مایگریشن‌های Alembic (طول شناسه revision حداکثر ۳۲ کاراکتر)
data/seed/                   # اسکریپت تولید و فایل‌های CSV نمونه فروشگاه تکنولوژی فارسی
infrastructure/              # اسکریپت entrypoint و چک‌لیست استقرار (DEPLOYMENT.md)
tests/                       # تست‌های واحد و یکپارچه
```

---

## ماتریس نقش‌ها و دسترسی‌ها

| قابلیت | مشتری (`customer`) | پشتیبان (`support`) | ادمین (`admin`) | مالک (`owner`) |
| --- | :---: | :---: | :---: | :---: |
| مرور کاتالوگ، ثبت سفارش، ارسال رسید، اتصال به پشتیبانی | ✅ | ✅ | ✅ | ✅ |
| مشاهده/مدیریت تیکت‌ها، مشاهده سفارش‌ها و مشتریان | — | ✅ | ✅ | ✅ |
| مدیریت دسته‌بندی، ویژگی، محصول، موجودی و CSV | — | — | ✅ | ✅ |
| تغییر وضعیت سفارش، بررسی/تأیید پرداخت، گزارش فروش SQL، لیست مدیران | — | — | ✅ | ✅ |
| افزودن/حذف مدیر (`/addadmin`، `/removeadmin`)، ابزار `set_card` / `/setcard`، حالت `/dev` | — | — | — | ✅ |

> **ابزارهایی که هرگز در اختیار LLM قرار نمی‌گیرند:** `approve_payment`، `reject_payment`، `add_admin`، `remove_admin` و اجرای مستقیم SQL.

---

## دستورات ربات

### عمومی و فروشگاهی
- `/start` — ثبت‌نام و خوش‌آمدگویی
- `/help` — نمایش دستورات مجاز بر اساس نقش
- `/myrole` — نمایش شناسه عددی تلگرام، نقش و وضعیت حساب
- `/categories [parent_id]` — مرور دسته‌بندی‌ها با دکمه‌های شیشه‌ای
- `/category <id>` — جزئیات و ویژگی‌های یک دسته
- `/products [keyword]` — جست‌وجوی محصولات فعال (۱۰ مورد در هر صفحه)
- `/product <id>` — جزئیات کامل محصول
- `/orders` — لیست سفارش‌های اخیر شما (صفحه‌بندی‌شده)
- `/order <id>` — مشاهده جزئیات سفارش
- `/paymentinfo` — نمایش شماره کارت و راهنمای واریز فروشگاه
- `/pay <order_id> <رسید>` — ثبت رسید متنی (یا ارسال عکس/PDF با کپشن `/pay <order_id>`)

### مدیریت و پشتیبانی
- `/mode customer|admin` — جابه‌جایی حالت چت کارکنان
- `/tickets [open|assigned|resolved]` — مشاهده و مدیریت تیکت‌های پشتیبانی
- `/pendingpayments` — بررسی رسیدهای در انتظار همراه با دکمه‌های تأیید/رد
- `/addcategory <نام> | [توضیح] | [parent_id]` — ایجاد دسته‌بندی
- `/addattr <cat_id> | <نام> | <نوع> | [الزامی] | [فیلتر] | [واحد] | [v1,v2]` — افزودن ویژگی پویا
- `/addproduct <cat_id> | <نام> | <قیمت> | <موجودی> | [توضیح] | [k=v,...]` — ایجاد محصول
- `/setstock <id> <set|increase|decrease> <تعداد>` — تغییر ایمن موجودی
- `/archiveproduct <id>` — بایگانی نرم محصول
- `/csvtemplate <categories|attrs|products>` — دریافت فایل قالب CSV
- `/exportcategories`، `/exportattrs`، `/exportproducts` — خروجی CSV با کدگذاری UTF-8-SIG
- ارسال فایل CSV با کپشن `/importcategories`، `/importattrs` یا `/importproducts` (یا ارسال مستقیم فایل در حالت `admin` برای تشخیص خودکار)

### فقط مالک (`owner`)
- `/admins` — لیست مدیران و پشتیبان‌ها (`admin` به بالا)
- `/addadmin <telegram_id> [admin|support]` — اعطای دسترسی
- `/removeadmin <telegram_id>` — لغو فوری دسترسی مدیریتی
- `/setcard <شماره کارت> | <نام صاحب حساب> | [بانک] | [شبا] | [توضیح]` — ویرایش اطلاعات پرداخت فروشگاه (همچنین از طریق ابزار `set_card` ایجنت مالک)
- `/dev` / `/dadev` — فعال یا غیرفعال کردن نمایش زنده مسیر گره‌های گراف

---

## متغیرهای محیطی (`.env`)

فایل `.env.example` را با نام `.env` کپی کرده و مقادیر زیر را تکمیل کنید (فایل `.env` هرگز نباید commit شود):

| متغیر | توضیح | پیش‌فرض |
| --- | --- | --- |
| `APP_NAME` | نام برنامه | `CartPilot` |
| `APP_ENV` | `development`، `production` یا `testing` | `development` |
| `DEBUG` | حالت دیباگ | `false` |
| `LOG_LEVEL` | سطح لاگ (`INFO`، `DEBUG` و ...) | `INFO` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | مشخصات کانتینر PostgreSQL | `cartpilot` |
| `DATABASE_URL` | آدرس غیرهمزمان دیتابیس (`postgresql+asyncpg://...`) | `localhost:5432/cartpilot` |
| `TELEGRAM_BOT_TOKEN` | توکن دریافتی از `@BotFather` | *(الزامی)* |
| `TELEGRAM_MODE` | `polling` (توسعه محلی) یا `webhook` (عملیاتی) | `polling` |
| `TELEGRAM_WEBHOOK_URL` | آدرس HTTPS عمومی وبهوک | *(فقط در حالت webhook)* |
| `TELEGRAM_WEBHOOK_PATH` | مسیر endpoint وبهوک در FastAPI | `/telegram/webhook` |
| `TELEGRAM_WEBHOOK_SECRET` | کلید تصادفی برای بررسی هدر `X-Telegram-Bot-Api-Secret-Token` | *(توصیه‌شده در پروداکشن)* |
| `OWNER_TELEGRAM_ID` | شناسه عددی تلگرام مالک اولیه | *(الزامی)* |
| `LLM_API_KEY` | کلید API ارائه‌دهنده مدل (مثلاً OpenRouter) | *(الزامی برای AI)* |
| `LLM_MODEL` | نام مدل (مثلاً `openrouter/openai/gpt-4o-mini`) | `openrouter/openai/gpt-4o-mini` |
| `LLM_PROVIDER_URL` | آدرس پایه سازگار با OpenAI | `https://openrouter.ai/api/v1` |
| `REDIS_URL` | آدرس Redis اختیاری (پروفایل `cache`) | *(اختیاری)* |

---

## راه‌اندازی محلی

1. ساخت محیط مجازی Python 3.12 و نصب وابستگی‌ها (شامل AI و چک‌پوینتر پایدار PostgreSQL):
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[ai,postgres-checkpoint,dev]"
   ```
2. کپی کردن `.env.example` به `.env` و مقداردهی `TELEGRAM_BOT_TOKEN`، `OWNER_TELEGRAM_ID`، `DATABASE_URL` و `LLM_API_KEY`.
3. راه‌اندازی PostgreSQL و انتظار برای آماده شدن سرویس:
   ```powershell
   docker compose up -d --wait postgres
   ```
4. اجرای مایگریشن‌ها:
   ```powershell
   alembic upgrade head
   ```
5. اجرای FastAPI و ربات تلگرام (حالت polling):
   ```powershell
   uvicorn app.main:app --reload
   ```
   یا اجرای مستقل polling:
   ```powershell
   python -m app.bot.polling
   ```

### بارگذاری دیتای نمونه فارسی
فایل‌های CSV تست‌شده در مسیر `data/seed/` قرار دارند:
1. `categories.csv` (۱۴ دسته در ۳ سطح)
2. `category_attributes.csv` (۷۳ ویژگی)
3. `products.csv` (۱۵۰ محصول)

این فایل‌ها را به همین ترتیب در حالت `admin` با کپشن‌های `/importcategories`، `/importattrs` و `/importproducts` (یا آپلود مستقیم) برای ربات ارسال کنید.

---

## استقرار در محیط عملیاتی (Docker و Webhook)

1. چک‌لیست کامل استقرار در [`infrastructure/DEPLOYMENT.md`](infrastructure/DEPLOYMENT.md) موجود است.
2. متغیرهای `APP_ENV=production`، `DEBUG=false`، `TELEGRAM_MODE=webhook`، `TELEGRAM_WEBHOOK_URL` و یک `TELEGRAM_WEBHOOK_SECRET` تصادفی و قوی تنظیم کنید.
3. یک reverse proxy با TLS (مثل Nginx، Caddy یا Traefik) مقابل پورت `8000` قرار دهید.
4. سرویس را اجرا کنید:
   ```bash
   docker compose up -d --build
   ```
5. مسیرهای بررسی سلامت:
   - `GET /health` — وضعیت زنده بودن سرویس
   - `GET /ready` — وضعیت اتصال به دیتابیس

---

## ویرایش متن‌ها و تغییر زبان

تمام پیام‌های ثابت ربات و برچسب دکمه‌های شیشه‌ای در فایل [`app/bot/messages.py`](app/bot/messages.py) متمرکز شده‌اند. هنگام ویرایش یا ترجمه، نام `{placeholder}`ها، دستورات `/` و تگ‌های HTML را حفظ کنید.

---

## تست و بررسی کیفیت کد

```powershell
pytest -q
ruff check .
ruff format --check .
```

تست‌ها با SQLite درون‌حافظه، مدل زبانی ساختگی و بات شبیه‌سازی‌شده اجرا می‌شوند و نیازی به کلید API یا PostgreSQL فعال ندارند.

---

## رفع اشکالات رایج

- **خطای `429 RateLimitError` روی مدل‌های `:free` در OpenRouter:** استخر رایگان به‌صورت عمومی به اشتراک گذاشته می‌شود و گاهی محدود می‌شود. `LLM_MODEL` را به یک مدل اقتصادی غیررایگان (مثل `openrouter/openai/gpt-4o-mini` یا `openrouter/google/gemini-2.5-flash`) تغییر دهید.
- **خطای طول شناسه مایگریشن در PostgreSQL:** ستون `alembic_version.version_num` به‌صورت پیش‌فرض `VARCHAR(32)` است؛ شناسه revisionهای جدید را حداکثر ۳۲ کاراکتر نگه دارید.
- **هشدار بازگشت به چک‌پوینتر درون‌حافظه:** با اجرای `pip install -e ".[postgres-checkpoint]"`، تاریخچه مکالمات به‌صورت پایدار در PostgreSQL ذخیره می‌شود.
