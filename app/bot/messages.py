"""Centralized static Telegram messages and inline button labels (Persian / فارسی).

Edit this file to customize wording or switch the bot to another language.
Keep ``{placeholder}`` names, slash commands, and HTML tags intact.
"""

# ---------------------------------------------------------------------------
# Common & Auth
# ---------------------------------------------------------------------------
PERMISSION_DENIED = "شما دسترسی انجام این عملیات را ندارید."
GENERIC_ERROR = "هنگام پردازش درخواست شما خطایی رخ داد. لطفاً دوباره تلاش کنید."

START_WELCOME = (
    "به <b>CartPilot</b> خوش آمدید، {display_name}!\n"
    "<i>دستیار هوشمند فروشگاه در تلگرام</i>\n"
    "\n"
    "حساب شما با نقش <code>{role}</code> فعال است.\n"
    "برای مشاهده دستورات از /help استفاده کنید."
)

HELP_HEADER = (
    "<b>دستورات CartPilot</b>\n"
    "/start — ثبت‌نام و شروع کار با CartPilot\n"
    "/help — نمایش دستورات در دسترس\n"
    "/myrole — نمایش شناسه تلگرام و نقش فعلی شما\n"
    "/reset — شروع گفتگوی جدید (پاک کردن حافظه مکالمه بدون تغییر سفارش‌ها)\n"
    "\n"
    "<b>فروشگاه</b>\n"
    "/categories [parent_id] — مرور دسته‌بندی‌ها\n"
    "/category &lt;id&gt; — مشاهده جزئیات و ویژگی‌های دسته\n"
    "/products [keyword] — جست‌وجوی محصولات فعال\n"
    "/product &lt;id&gt; — مشاهده جزئیات محصول\n"
    "/orders — لیست سفارش‌های اخیر شما\n"
    "/order &lt;id&gt; — مشاهده جزئیات سفارش\n"
    "/paymentinfo — مشاهده شماره کارت و راهنمای پرداخت\n"
    "/pay &lt;order_id&gt; &lt;text&gt; — ثبت رسید متنی (یا ارسال عکس/PDF رسید)"
)
HELP_CATALOG_ADMIN_TITLE = "<b>مدیریت کاتالوگ</b>"
HELP_ADDCATEGORY = "/addcategory &lt;نام&gt; | [توضیح] | [parent_id]"
HELP_ADDATTR = "/addattr &lt;cat_id&gt; | &lt;نام&gt; | &lt;نوع&gt; | [الزامی] | [فیلتر] | [واحد]"
HELP_ADDPRODUCT = (
    "/addproduct &lt;cat_id&gt; | &lt;نام&gt; | &lt;قیمت&gt; | &lt;موجودی&gt; | [توضیح] | [k=v]"
)
HELP_ARCHIVEPRODUCT = "/archiveproduct &lt;id&gt; — بایگانی کردن محصول"
HELP_CSVTEMPLATE = "/csvtemplate &lt;categories|attrs|products&gt;"
HELP_EXPORT_CSV = "/exportcategories /exportattrs /exportproducts"
HELP_SETSTOCK = "/setstock &lt;id&gt; &lt;set|increase|decrease&gt; &lt;تعداد&gt;"
HELP_TICKETS = "/tickets [open|assigned|resolved] — مدیریت تیکت‌های پشتیبانی"
HELP_PENDING_PAYMENTS = "/pendingpayments — بررسی رسیدهای پرداخت در انتظار"
HELP_ADMIN_TITLE = "<b>مدیریت سیستم</b>"
HELP_ADMINS = "/admins — لیست مدیران و پشتیبان‌ها"
HELP_ADDADMIN = "/addadmin &lt;telegram_id&gt; [admin|support] — اعطای نقش مدیریتی"
HELP_REMOVEADMIN = "/removeadmin &lt;telegram_id&gt; — لغو دسترسی مدیریتی"
HELP_SETCARD = "/setcard &lt;شماره کارت&gt; | &lt;نام صاحب حساب&gt; | [بانک] | [شبا] | [توضیح]"
HELP_DEV_MODE = "/dev / /dadev — فعال یا غیرفعال کردن نمایش زنده مسیر گره‌های گراف"
HELP_CHAT_MODE_TITLE = "<b>حالت گفتگو</b>"
HELP_CHAT_MODE = "/mode customer|admin — جابه‌جایی بین گفتگوی مشتری و ادمین"
HELP_FOOTER = "<i>برای گفتگو با دستیار هوش مصنوعی، پیام خود را به زبان ساده بفرستید.</i>"

MYROLE_CARD = (
    "<b>حساب کاربری شما</b>\n"
    "شناسه تلگرام: <code>{telegram_id}</code>\n"
    "نقش: <code>{role}</code>\n"
    "وضعیت: <code>{status}</code>"
)
STATUS_ACTIVE = "فعال"
STATUS_INACTIVE = "غیرفعال"

MODE_DENIED = "شما اجازه تغییر به حالت ادمین را ندارید."
MODE_USAGE = (
    "حالت فعلی: <code>{current}</code>\n"
    "نحوه استفاده: <code>/mode customer</code> یا <code>/mode admin</code>"
)
MODE_SWITCHED = "حالت گفتگو به <code>{mode}</code> تغییر کرد."

DEV_DENIED = "شما اجازه استفاده از حالت توسعه‌دهنده را ندارید."
DEV_ENABLED = (
    "🛠 <b>حالت توسعه‌دهنده (Dev mode) فعال شد.</b>\n"
    "هر گره گراف یک پیام ردیابی زنده جداگانه ارسال می‌کند.\n"
    "برای غیرفعال‌سازی از /dadev استفاده کنید."
)
DEV_DISABLED = "حالت توسعه‌دهنده غیرفعال شد. پیام‌های ردیابی زنده متوقف شدند."
RESET_SUCCESS = (
    "حافظه گفتگوی حالت <code>{mode}</code> پاک شد. می‌توانید گفتگوی جدیدی را شروع کنید!\n"
    "<i>(حساب کاربری، سفارش‌ها و پرداخت‌های شما بدون تغییر باقی ماندند.)</i>"
)

ADMIN_AGENT_UNAVAILABLE = "دستیار هوش مصنوعی ادمین در حال حاضر در دسترس نیست."
CUSTOMER_AGENT_UNAVAILABLE = (
    "دستیار هوش مصنوعی فروش در حال حاضر در دسترس نیست. برای مشاهده دستورات از /help استفاده کنید."
)
EXPORTED_CAPTION = "فایل <code>{filename}</code> خروجی گرفته شد."
CSV_IMPORT_PROMPT_SUGGESTED = (
    "برای بارگذاری فایل CSV جدول <b>{suggested}</b>، دکمه زیر را بزنید:"
)
CSV_IMPORT_PROMPT_CHOOSE = "انتخاب کنید کدام جدول را می‌خواهید از طریق CSV وارد کنید:"

# ---------------------------------------------------------------------------
# Staff / Admin Management
# ---------------------------------------------------------------------------
ADDADMIN_USAGE = "نحوه استفاده: <code>/addadmin &lt;telegram_id&gt; [admin|support]</code>"
ADDADMIN_INVALID_ID = "لطفاً یک شناسه تلگرام عددی و معتبر وارد کنید."
ADDADMIN_INVALID_ROLE = (
    "نقش نامعتبر است. مقادیر مجاز: <code>admin</code>، <code>support</code>."
)
ADDADMIN_SUCCESS = (
    "نقش کاربر تلگرام <code>{telegram_id}</code> به <code>{role}</code> تغییر یافت."
)
REMOVEADMIN_USAGE = "نحوه استفاده: <code>/removeadmin &lt;telegram_id&gt;</code>"
REMOVEADMIN_SUCCESS = (
    "دسترسی مدیریتی کاربر تلگرام <code>{telegram_id}</code> حذف شد. "
    "نقش فعلی: <code>{role}</code>."
)
ADMINS_EMPTY = "هیچ حساب مدیریتی یافت نشد."
ADMINS_TITLE = "<b>لیست مدیران و پشتیبان‌ها</b>"
ADMINS_INACTIVE_TAG = " [غیرفعال]"

# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------
ORDERS_EMPTY = "شما هنوز سفارشی ثبت نکرده‌اید."
ORDERS_PAGE_TITLE = "<b>سفارش‌های شما — صفحه {page_num}</b>"
ORDERS_PAGE_EMPTY = "<i>سفارشی در این صفحه وجود ندارد.</i>"
ORDERS_MORE_HINT = "\nبرای جزئیات کامل از <code>/order &lt;id&gt;</code> استفاده کنید."
ORDER_USAGE = "نحوه استفاده: <code>/order &lt;order_id&gt;</code>"
ORDER_DETAIL_HEADER = (
    "<b>سفارش #{order_id}</b>\n"
    "وضعیت: <code>{state}</code>\n"
    "مبلغ کل: <code>{total}</code>\n"
    "آدرس: {address}\n"
    "تلفن: <code>{phone}</code>\n"
    "\n"
    "<b>اقلام سفارش:</b>"
)

# ---------------------------------------------------------------------------
# Catalog Commands & Interactive Storefront
# ---------------------------------------------------------------------------
CATEGORIES_USAGE = "نحوه استفاده: <code>/categories [parent_id]</code>"
CATEGORIES_SUB_EMPTY = "زیردسته‌ای برای دسته‌بندی <code>{parent_id}</code> یافت نشد."
CATEGORIES_EMPTY = "هنوز هیچ دسته‌بندی ثبت نشده است."
CATEGORIES_SUB_TITLE = "<b>زیردسته‌های {name}</b>"
CATEGORIES_ROOT_TITLE = "<b>دسته‌بندی‌ها</b>\nیک دسته‌بندی را برای مشاهده انتخاب کنید:"
CATEGORY_BROWSE_TITLE = (
    "<b>دسته‌بندی: {name}</b>\nیک زیردسته انتخاب کنید یا همه محصولات را ببینید:"
)
CATEGORY_USAGE = "نحوه استفاده: <code>/category &lt;category_id&gt;</code>"
CATEGORY_DETAIL_TITLE = "<b>دسته‌بندی #{category_id}: {name}</b>"
CATEGORY_PARENT_LINE = "شناسه دسته والد: <code>{parent_id}</code>"
CATEGORY_ATTRS_TITLE = "\n<b>ویژگی‌ها:</b>"
CATEGORY_ATTRS_EMPTY = "\n<i>هنوز ویژگی سفارشی تعریف نشده است.</i>"

PRODUCTS_EMPTY_KEYWORD = "محصولی با عبارت <code>{keyword}</code> پیدا نشد."
PRODUCTS_EMPTY = "هنوز محصول فعالی ثبت نشده است."
PRODUCTS_SEARCH_TITLE = "<b>نتایج جست‌وجو برای «{keyword}» — صفحه 1</b>"
PRODUCTS_PAGE_TITLE = "<b>محصولات — صفحه {page_num}</b>"
PRODUCTS_CATEGORY_PAGE_TITLE = "<b>محصولات {category_name} — صفحه {page_num}</b>"
PRODUCTS_TAP_HINT = "\nبرای مشاهده مشخصات یا ثبت سفارش، روی محصول بزنید:"
PRODUCTS_NONE_ON_PAGE = "\n<i>محصولی در این صفحه وجود ندارد.</i>"
PRODUCTS_NONE_HERE = "\n\n<i>هنوز محصول فعالی در این بخش موجود نیست.</i>"
PRODUCT_USAGE = "نحوه استفاده: <code>/product &lt;product_id&gt;</code>"
PRODUCT_ARCHIVED_TAG = " <i>[بایگانی‌شده]</i>"
PRODUCT_OUT_OF_STOCK = "متأسفانه این محصول ناموجود است."
PRODUCT_ORDER_STARTING = "در حال شروع ثبت سفارش…"
PRODUCT_ORDER_FALLBACK = (
    "برای سفارش <b>{name}</b> (#{product_id})، "
    "لطفاً تعداد، آدرس تحویل و شماره تماس خود را ارسال کنید."
)
PRODUCT_ORDER_PROMPT = (
    "می‌خواهم محصول '{name}' (کد #{product_id}) را سفارش دهم. "
    "لطفاً تعداد، آدرس تحویل و شماره تماس را از من بپرس."
)
PRODUCT_SPECS_TITLE = "\n<b>مشخصات فنی:</b>"
PRODUCT_ATTRS_TITLE = "<b>ویژگی‌ها:</b>"
PRODUCT_CATEGORY_LINE = "دسته‌بندی: {category_name} (کد: <code>{category_id}</code>)"
PRODUCT_PRICE_STOCK_LINE = "قیمت: <code>{price}</code> | موجودی: <code>{inventory}</code>"
PRODUCT_DESCRIPTION_LINE = "توضیحات: {description}"
PRODUCT_MEDIA_LINE = "تعداد رسانه: <code>{count}</code>"

ADDCATEGORY_USAGE = (
    "نحوه استفاده: <code>/addcategory &lt;نام&gt; | [توضیح] | [parent_id]</code>"
)
PARENT_ID_INVALID = "مقدار parent_id باید یک عدد صحیح مثبت باشد."
CATEGORY_CREATED = "دسته‌بندی <code>#{category_id}</code> <b>{name}</b> ایجاد شد."
ADDATTR_USAGE = (
    "نحوه استفاده: <code>/addattr &lt;category_id&gt; | &lt;arg_name&gt; | "
    "&lt;string|integer|decimal|boolean&gt; | [required=true|false] | "
    "[filterable=true|false] | [unit] | [val1,val2,...]</code>"
)
CATEGORY_ID_INVALID = "مقدار category_id باید یک عدد صحیح مثبت باشد."
ATTR_TYPE_INVALID = "نوع نامعتبر است. مقادیر مجاز: string، integer، decimal، boolean."
ATTR_FLAGS_INVALID = "مقادیر required و filterable باید true یا false باشند."
ATTR_CREATED = (
    "ویژگی <code>{arg_name}</code> ({data_type}) به دسته‌بندی "
    "<code>#{category_id}</code> اضافه شد."
)
ADDPRODUCT_USAGE = (
    "نحوه استفاده: <code>/addproduct &lt;category_id&gt; | &lt;نام&gt; | &lt;قیمت&gt; | "
    "&lt;موجودی&gt; | [توضیح] | [key=val,key2=val2]</code>"
)
PRICE_INVALID = "قیمت باید یک عدد معتبر باشد."
INVENTORY_INVALID = "موجودی باید یک عدد صحیح غیرمنفی باشد."
ATTR_PAIR_INVALID = "جفت ویژگی <code>{pair}</code> نامعتبر است. از قالب key=value استفاده کنید."
PRODUCT_CREATED_PREFIX = "محصول ایجاد شد!\n\n"
SETSTOCK_USAGE = (
    "نحوه استفاده: <code>/setstock &lt;product_id&gt; &lt;set|increase|decrease&gt; "
    "&lt;تعداد&gt;</code>"
)
PRODUCT_ID_INVALID = "مقدار product_id باید یک عدد صحیح مثبت باشد."
OPERATION_INVALID = "عملیات نامعتبر است. مقادیر مجاز: set، increase، decrease."
QUANTITY_INVALID = "تعداد باید یک عدد صحیح غیرمنفی باشد."
STOCK_UPDATED = (
    "موجودی محصول <b>{name}</b> (#{product_id}) به <code>{inventory}</code> به‌روز شد."
)
ARCHIVEPRODUCT_USAGE = "نحوه استفاده: <code>/archiveproduct &lt;product_id&gt;</code>"
PRODUCT_ARCHIVED = "محصول <code>#{product_id}</code> <b>{name}</b> بایگانی شد."

# ---------------------------------------------------------------------------
# Payments & Store Payment Info
# ---------------------------------------------------------------------------
STORE_CARD_NOT_CONFIGURED = (
    "اطلاعات کارت بانکی فروشگاه هنوز تنظیم نشده است. لطفاً با مدیر فروشگاه تماس بگیرید."
)
STORE_PAYMENT_HEADER = "<b>اطلاعات پرداخت — {store_name}</b>"
STORE_BANK_LINE = "بانک: {bank_name}"
STORE_CARD_LINE = "شماره کارت: <code>{card_number}</code>"
STORE_HOLDER_LINE = "نام صاحب کارت: {card_holder_name}"
STORE_IBAN_LINE = "شماره شبا (IBAN): <code>{iban}</code>"
STORE_PAYMENT_FOOTER = (
    "\nپس از واریز، عکس، فایل PDF یا متن کامل رسید را ارسال کنید "
    "(یا از دستور <code>/pay &lt;order_id&gt; &lt;رسید&gt;</code> استفاده کنید)."
)
SETCARD_USAGE = (
    "نحوه استفاده: <code>/setcard &lt;شماره کارت&gt; | &lt;نام صاحب حساب&gt; | "
    "[نام بانک] | [شبا] | [توضیح]</code>"
)
SETCARD_UPDATED_PREFIX = "اطلاعات پرداخت فروشگاه به‌روز شد!\n\n"

PAY_PHOTO_USAGE = (
    "نحوه استفاده: عکس رسید را با کپشن <code>/pay &lt;id&gt;</code> ارسال کنید."
)
PAY_DOC_USAGE = (
    "نحوه استفاده: فایل رسید را با کپشن <code>/pay &lt;id&gt;</code> ارسال کنید."
)
PAY_TEXT_USAGE = (
    "<b>ثبت رسید پرداخت</b>\n"
    "• رسید متنی: <code>/pay &lt;order_id&gt; &lt;کد پیگیری یا توضیح&gt;</code>\n"
    "• رسید تصویری / PDF: فایل را با کپشن <code>/pay &lt;order_id&gt;</code> ارسال کنید"
)
ORDER_ID_INVALID = "مقدار order_id باید یک عدد صحیح مثبت باشد."
PAY_PHOTO_SUBMITTED = (
    "عکس رسید برای سفارش <code>#{order_id}</code> (پرداخت <code>#{payment_id}</code>) "
    "دریافت شد. مدیر فروشگاه به‌زودی آن را بررسی و تأیید می‌کند."
)
PAY_DOC_SUBMITTED = (
    "فایل رسید برای سفارش <code>#{order_id}</code> (پرداخت <code>#{payment_id}</code>) "
    "دریافت شد. مدیر فروشگاه به‌زودی آن را بررسی و تأیید می‌کند."
)
PAY_TEXT_SUBMITTED = (
    "رسید پرداخت برای سفارش <code>#{order_id}</code> (پرداخت <code>#{payment_id}</code>) "
    "ثبت شد. مدیر فروشگاه به‌زودی آن را بررسی و تأیید می‌کند."
)
PAY_CONFIRMED_SUBMITTED = (
    "رسید برای سفارش <code>#{order_id}</code> (پرداخت <code>#{payment_id}</code>) "
    "ارسال شد. مدیر فروشگاه به‌زودی آن را بررسی و تأیید می‌کند."
)
PENDING_PAYMENTS_EMPTY = "هیچ پرداخت در انتظار بررسی وجود ندارد."
PAYMENT_NEW_HEADER = "<b>رسید پرداخت جدید</b>\n"
PAYMENT_DECISION_APPROVED_LABEL = "✅ تأیید شد"
PAYMENT_DECISION_REJECTED_LABEL = "❌ رد شد"
PAYMENT_APPROVED_CUSTOMER = (
    "پرداخت <code>#{payment_id}</code> برای سفارش <code>#{order_id}</code> "
    "<b>تأیید</b> شد! سفارش شما اکنون قطعی شده است."
)
PAYMENT_REJECTED_CUSTOMER = (
    "پرداخت <code>#{payment_id}</code> برای سفارش <code>#{order_id}</code> "
    "<b>رد</b> شد. می‌توانید رسید جدید را با "
    "<code>/pay {order_id} &lt;کد پیگیری&gt;</code> یا ارسال عکس با کپشن "
    "<code>/pay {order_id}</code> ثبت کنید."
)
PAYMENT_DECISION_STAMP = (
    "\n\n<b>{decision_label}</b> توسط {actor_label} (وضعیت سفارش: <code>{order_state}</code>)"
)
PAYMENT_DECISION_TOAST = "پرداخت #{payment_id}: {status}"
RECEIPT_NO_AWAITING_ORDERS = (
    "فایل/متن ({kind_label}) دریافت شد، اما در حال حاضر سفارش در انتظار پرداختی ندارید. "
    "برای مشاهده سفارش‌ها از /orders استفاده کنید."
)
RECEIPT_CONFIRM_SINGLE = (
    "شما سفارش <code>#{order_id}</code> را در انتظار پرداخت دارید "
    "(<code>{total}</code>).\n"
    "آیا این مورد به عنوان رسید پرداخت آن ثبت شود؟"
)
RECEIPT_CONFIRM_MULTIPLE = (
    "چند سفارش در انتظار پرداخت دارید. این رسید پرداخت مربوط به کدام سفارش است؟"
)
RECEIPT_CANCELLED = "ثبت رسید پرداخت لغو شد."
RECEIPT_ORIGINAL_MISSING = (
    "رسید اصلی پیدا نشد. لطفاً دوباره با دستور /pay <id> ارسال کنید."
)
RECEIPT_SUBMITTED_TOAST = "رسید ثبت شد!"
CANCELLED_TOAST = "لغو شد."

# ---------------------------------------------------------------------------
# Support Tickets
# ---------------------------------------------------------------------------
TICKET_NEW_HEADER = "<b>درخواست پشتیبانی انسانی جدید</b>\n"
TICKET_CARD_TITLE = "<b>تیکت پشتیبانی #{ticket_id}</b> — <code>{status}</code>"
TICKET_CARD_DEFAULT_CUSTOMER = "مشتری"
TICKET_CARD_OPEN_CHAT = "شروع گفتگو"
TICKET_CARD_CUSTOMER_LINE = "مشتری: {contact} (شناسه: <code>{telegram_id}</code>)"
TICKET_CARD_PHONE_LINE = "تلفن: <code>{phone}</code>"
TICKET_CARD_ORDER_LINE = "سفارش: <code>#{order_id}</code>{state_str}{total_str}"
TICKET_CARD_ASSIGNED_LINE = "واگذار شده به: {admin_label}"
TICKET_CARD_REASON_BLOCK = "\n<b>علت درخواست:</b>\n{reason}"
TICKETS_USAGE = "نحوه استفاده: <code>/tickets [open|assigned|resolved]</code>"
TICKETS_EMPTY = "تیکت پشتیبانی یافت نشد{status_suffix}."
TICKET_ASSIGNED_TOAST = "تیکت #{ticket_id} به شما واگذار شد."
TICKET_RESOLVED_TOAST = "تیکت #{ticket_id} بسته (حل‌شده) شد."
TICKET_RESOLVED_CUSTOMER = (
    "تیکت پشتیبانی شما <code>#{ticket_id}</code> به عنوان حل‌شده ثبت شد. "
    "اگر همچنان به راهنمایی نیاز دارید، هر زمان پیام بدهید!"
)

# ---------------------------------------------------------------------------
# CSV Batch Import / Export
# ---------------------------------------------------------------------------
CSV_TABLE_LABELS: dict[str, str] = {
    "categories": "دسته‌بندی‌ها",
    "attrs": "ویژگی‌ها",
    "products": "محصولات",
}
CSV_TOO_LARGE = "حجم فایل CSV بیش از حد مجاز است. حداکثر حجم مجاز 2 مگابایت است."
CSV_TEMPLATE_USAGE = "نحوه استفاده: <code>/csvtemplate &lt;categories|attrs|products&gt;</code>"
CSV_TEMPLATE_CAPTION = (
    "قالب آماده برای <code>{kind}</code>. برای ایجاد ردیف جدید ستون <code>id</code> را "
    "خالی بگذارید و برای ویرایش، <code>id</code> قبلی را وارد کنید."
)
CSV_EXPORT_CATEGORIES_CAPTION = (
    "خروجی دسته‌بندی‌ها (پس از ویرایش با کپشن <code>/importcategories</code> دوباره ارسال کنید)."
)
CSV_EXPORT_ATTRS_CAPTION = (
    "خروجی ویژگی‌ها (پس از ویرایش با کپشن <code>/importattrs</code> دوباره ارسال کنید)."
)
CSV_EXPORT_PRODUCTS_CAPTION = (
    "خروجی محصولات (پس از ویرایش با کپشن <code>/importproducts</code> دوباره ارسال کنید)."
)
CSV_IMPORT_CANCELLED = "وارد کردن CSV لغو شد."
CSV_IMPORT_ARMED = (
    "آماده است! فایل <code>.csv</code> مربوط به <b>{label}</b> را همین حالا ارسال کنید "
    "(نیازی به کپشن نیست)."
)
CSV_IMPORT_ARMED_TOAST = "فایل CSV {label} را ارسال کنید."
CSV_DETECTED_PROMPT = (
    "بر اساس سرستون‌ها، این فایل به عنوان CSV <b>{label}</b> تشخیص داده شد.\n"
    "آیا مایلید اکنون وارد شود؟"
)
CSV_UNKNOWN_PROMPT = (
    "فایل CSV دریافت شد، اما نوع جدول از روی سرستون‌ها قابل تشخیص نبود.\n"
    "این فایل مربوط به کدام جدول است؟"
)
CSV_ORIGINAL_MISSING = "فایل CSV اصلی پیدا نشد. لطفاً دوباره ارسال کنید."
CSV_DOWNLOAD_FAILED = "دانلود فایل CSV ناموفق بود."
CSV_IMPORT_FINISHED_TOAST = "وارد کردن {label} تمام شد!"
CSV_REPORT_HEADER = "<b>{label} تکمیل شد</b>"
CSV_REPORT_COUNTS = (
    "ایجاد شده: <code>{created}</code> | "
    "به‌روز شده: <code>{updated}</code> | "
    "ناموفق: <code>{failed}</code>"
)
CSV_REPORT_ERRORS_TITLE = "\n<b>خطاهای ردیف‌ها:</b>"
CSV_REPORT_MORE_ERRORS = "<i>...و {count} خطای دیگر.</i>"

# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------
PAGINATION_UNKNOWN_RESOURCE = "منبع صفحه‌بندی ناشناخته است."
ADMIN_PRODUCTS_PAGE_TITLE = "<b>محصولات (ادمین) — صفحه {page_num}</b>"
ADMIN_ORDERS_PAGE_TITLE = "<b>سفارش‌ها — صفحه {page_num}</b>"
ADMIN_CUSTOMERS_PAGE_TITLE = "<b>مشتریان — صفحه {page_num}</b>"
ADMIN_PAYMENTS_PAGE_TITLE = "<b>پرداخت‌های در انتظار — صفحه {page_num}</b>"

# ---------------------------------------------------------------------------
# Inline Keyboard Button Labels
# ---------------------------------------------------------------------------
BTN_VIEW_ALL_IN_CATEGORY = "📦 نمایش همه در {name}"
BTN_VIEW_ALL_PRODUCTS_HERE = "📦 نمایش همه محصولات این بخش"
BTN_BACK = "⬅️ بازگشت"
BTN_PREV = "⬅️ قبلی"
BTN_NEXT = "بعدی ➡️"
BTN_PAGE = "صفحه {page_num}"
BTN_BACK_TO_CATEGORIES = "⬅️ بازگشت به دسته‌بندی‌ها"
BTN_ORDER_PRODUCT = "🛒 سفارش این محصول"
BTN_BACK_TO_LIST = "⬅️ بازگشت به لیست"
BTN_CATEGORIES = "📁 دسته‌بندی‌ها"
BTN_ATTRIBUTES = "🏷 ویژگی‌ها"
BTN_PRODUCTS = "📦 محصولات"
BTN_CANCEL = "❌ انصراف"
BTN_IMPORT_SUGGESTED = "📥 وارد کردن {label}"
BTN_IMPORT_AS = "✅ وارد کردن به عنوان {label}"
BTN_APPROVE_PAYMENT = "✅ تأیید پرداخت"
BTN_REJECT_PAYMENT = "❌ رد پرداخت"
BTN_ORDER_CONFIRM = "✅ سفارش #{order_id} ({total})"
BTN_ASSIGN_TICKET = "👤 واگذاری به من"
BTN_RESOLVE_TICKET = "✅ ثبت به عنوان حل‌شده"

# ---------------------------------------------------------------------------
# Telegram "/" Command Menu Descriptions (BotCommand / setMyCommands)
# ---------------------------------------------------------------------------
BOT_COMMANDS: dict[str, str] = {
    "start": "شروع و ثبت‌نام در فروشگاه",
    "help": "نمایش راهنما و لیست دستورات",
    "categories": "مرور دسته‌بندی محصولات",
    "products": "جست‌وجو و مشاهده محصولات",
    "orders": "مشاهده سفارش‌های من",
    "paymentinfo": "شماره کارت و راهنمای پرداخت",
    "pay": "ثبت رسید پرداخت سفارش",
    "reset": "شروع گفتگوی جدید",
    "myrole": "مشاهده شناسه تلگرام و نقش",
    "mode": "تغییر حالت گفتگوی ادمین و مشتری",
    "tickets": "مشاهده و مدیریت تیکت‌های پشتیبانی",
    "pendingpayments": "بررسی رسیدهای در انتظار تأیید",
    "addcategory": "افزودن دسته‌بندی جدید",
    "addattr": "افزودن ویژگی به دسته‌بندی",
    "addproduct": "افزودن محصول جدید",
    "setstock": "به‌روزرسانی موجودی محصول",
    "archiveproduct": "بایگانی کردن محصول",
    "csvtemplate": "دریافت قالب فایل CSV",
    "exportcategories": "خروجی CSV دسته‌بندی‌ها",
    "exportattrs": "خروجی CSV ویژگی‌ها",
    "exportproducts": "خروجی CSV محصولات",
    "admins": "لیست مدیران و پشتیبان‌ها",
    "addadmin": "اعطای نقش ادمین یا پشتیبان",
    "removeadmin": "لغو دسترسی مدیریتی",
    "setcard": "تنظیم شماره کارت و اطلاعات پرداخت",
    "dev": "فعال کردن نمایش زنده گره‌های گراف",
    "dadev": "غیرفعال کردن نمایش زنده گره‌های گراف",
}
