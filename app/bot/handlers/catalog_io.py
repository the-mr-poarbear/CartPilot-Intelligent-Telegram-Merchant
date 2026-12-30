import html
import io
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.bot import messages as msg
from app.bot.chat_mode import get_effective_chat_mode
from app.bot.filters.role import HasPermissionFilter
from app.bot.keyboards.catalog_io import (
    CsvImportArmCallback,
    CsvImportConfirmCallback,
    CsvTable,
    build_csv_import_confirm_keyboard,
)
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.schemas.user import AuthContext
from app.services.batch_import_service import (
    CSV_TEMPLATES,
    BatchImportExportService,
    BatchImportResult,
    detect_csv_table,
)

logger = logging.getLogger(__name__)
router = Router(name="catalog_io")

_DENIED_MESSAGE = msg.PERMISSION_DENIED
_MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB

# Admin Telegram ID -> armed CSV target table waiting for next uncaptioned .csv upload.
_pending_csv_imports: dict[int, CsvTable] = {}

_TABLE_LABELS: dict[str, str] = msg.CSV_TABLE_LABELS


async def _run_csv_import(
    table: str,
    auth: AuthContext,
    batch_service: BatchImportExportService,
    raw: bytes,
) -> tuple[str, BatchImportResult]:
    if table == "categories":
        return "Categories Import", await batch_service.import_categories_csv(auth, raw)
    if table == "attrs":
        return "Attributes Import", await batch_service.import_attributes_csv(auth, raw)
    return "Products Import", await batch_service.import_products_csv(auth, raw)


def _is_admin_csv_upload(message: Message, auth: AuthContext | None = None) -> bool:
    """Match uncaptioned ``.csv`` uploads only for staff in ``admin`` mode."""
    if auth is None or get_effective_chat_mode(auth) != "admin":
        return False
    can_import = auth.has_permission(Permission.MANAGE_CATEGORIES) or auth.has_permission(
        Permission.MANAGE_PRODUCTS
    )
    if not can_import or message.document is None:
        return False
    fname = (message.document.file_name or "").lower()
    mime = (message.document.mime_type or "").lower()
    return fname.endswith(".csv") or mime in ("text/csv", "application/csv")


def _format_import_report(label: str, result: BatchImportResult) -> str:
    lines = [
        msg.CSV_REPORT_HEADER.format(label=html.escape(label)),
        msg.CSV_REPORT_COUNTS.format(
            created=result.created,
            updated=result.updated,
            failed=len(result.errors),
        ),
    ]
    if result.errors:
        lines.append(msg.CSV_REPORT_ERRORS_TITLE)
        for err in result.errors[:15]:
            lines.append(f"• Row {err.row}: {html.escape(err.message)}")
        if len(result.errors) > 15:
            lines.append(msg.CSV_REPORT_MORE_ERRORS.format(count=len(result.errors) - 15))
    return "\n".join(lines)


async def _download_csv_bytes(message: Message) -> bytes | None:
    doc = message.document
    if doc is None or message.bot is None:
        return None
    if doc.file_size and doc.file_size > _MAX_CSV_BYTES:
        await message.answer(msg.CSV_TOO_LARGE)
        return None

    buf = io.BytesIO()
    await message.bot.download(doc, destination=buf)
    return buf.getvalue()


@router.message(Command("csvtemplate"), HasPermissionFilter(Permission.MANAGE_PRODUCTS))
async def cmd_csvtemplate(message: Message, command: CommandObject) -> None:
    """Send a ready-to-fill CSV template file for categories, attrs, or products."""
    kind = (command.args or "").strip().lower()
    if kind not in CSV_TEMPLATES:
        await message.answer(msg.CSV_TEMPLATE_USAGE)
        return

    data = CSV_TEMPLATES[kind].encode("utf-8-sig")
    await message.answer_document(
        BufferedInputFile(data, filename=f"{kind}_template.csv"),
        caption=msg.CSV_TEMPLATE_CAPTION.format(kind=kind),
    )


@router.message(Command("csvtemplate"))
async def cmd_csvtemplate_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


# --- Exports ---


@router.message(Command("exportcategories"), HasPermissionFilter(Permission.MANAGE_CATEGORIES))
async def cmd_export_categories(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    data = await batch_service.export_categories_csv(auth)
    await message.answer_document(
        BufferedInputFile(data, filename="categories.csv"),
        caption=msg.CSV_EXPORT_CATEGORIES_CAPTION,
    )


@router.message(Command("exportcategories"))
async def cmd_export_categories_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("exportattrs"), HasPermissionFilter(Permission.MANAGE_CATEGORIES))
async def cmd_export_attrs(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    data = await batch_service.export_attributes_csv(auth)
    await message.answer_document(
        BufferedInputFile(data, filename="category_attributes.csv"),
        caption=msg.CSV_EXPORT_ATTRS_CAPTION,
    )


@router.message(Command("exportattrs"))
async def cmd_export_attrs_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("exportproducts"), HasPermissionFilter(Permission.MANAGE_PRODUCTS))
async def cmd_export_products(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    data = await batch_service.export_products_csv(auth)
    await message.answer_document(
        BufferedInputFile(data, filename="products.csv"),
        caption=msg.CSV_EXPORT_PRODUCTS_CAPTION,
    )


@router.message(Command("exportproducts"))
async def cmd_export_products_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


# --- Imports (document uploads with caption /import*) ---


@router.message(
    F.document & F.caption.regexp(r"^/importcategories(@\w+)?(\s|$)"),
    HasPermissionFilter(Permission.MANAGE_CATEGORIES),
)
async def handle_import_categories(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    raw = await _download_csv_bytes(message)
    if raw is None:
        return
    try:
        result = await batch_service.import_categories_csv(auth, raw)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return
    await message.answer(_format_import_report("Categories Import", result))


@router.message(F.document & F.caption.regexp(r"^/importcategories(@\w+)?(\s|$)"))
async def handle_import_categories_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(
    F.document & F.caption.regexp(r"^/importattrs(@\w+)?(\s|$)"),
    HasPermissionFilter(Permission.MANAGE_CATEGORIES),
)
async def handle_import_attrs(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    raw = await _download_csv_bytes(message)
    if raw is None:
        return
    try:
        result = await batch_service.import_attributes_csv(auth, raw)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return
    await message.answer(_format_import_report("Attributes Import", result))


@router.message(F.document & F.caption.regexp(r"^/importattrs(@\w+)?(\s|$)"))
async def handle_import_attrs_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(
    F.document & F.caption.regexp(r"^/importproducts(@\w+)?(\s|$)"),
    HasPermissionFilter(Permission.MANAGE_PRODUCTS),
)
async def handle_import_products(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    raw = await _download_csv_bytes(message)
    if raw is None:
        return
    try:
        result = await batch_service.import_products_csv(auth, raw)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return
    await message.answer(_format_import_report("Products Import", result))


@router.message(F.document & F.caption.regexp(r"^/importproducts(@\w+)?(\s|$)"))
async def handle_import_products_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


# --- Interactive CSV Import (Chat -> Button -> Upload, OR Direct Upload -> Auto-Detect) ---


@router.callback_query(CsvImportArmCallback.filter())
async def handle_csv_arm_callback(
    callback: CallbackQuery,
    callback_data: CsvImportArmCallback,
    auth: AuthContext,
) -> None:
    can_import = auth.has_permission(Permission.MANAGE_CATEGORIES) or auth.has_permission(
        Permission.MANAGE_PRODUCTS
    )
    if not can_import:
        await callback.answer(_DENIED_MESSAGE, show_alert=True)
        return

    if callback_data.table == "cancel":
        _pending_csv_imports.pop(auth.telegram_id, None)
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(msg.CSV_IMPORT_CANCELLED, reply_markup=None)
            except Exception:
                logger.debug("Could not edit cancelled CSV arm message", exc_info=True)
        await callback.answer(msg.CANCELLED_TOAST)
        return

    table = callback_data.table
    required = (
        Permission.MANAGE_PRODUCTS if table == "products" else Permission.MANAGE_CATEGORIES
    )
    if not auth.has_permission(required):
        await callback.answer(_DENIED_MESSAGE, show_alert=True)
        return

    _pending_csv_imports[auth.telegram_id] = table
    label = _TABLE_LABELS[table]
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                msg.CSV_IMPORT_ARMED.format(label=label),
                reply_markup=None,
            )
        except Exception:
            logger.debug("Could not edit CSV arm prompt", exc_info=True)
    await callback.answer(msg.CSV_IMPORT_ARMED_TOAST.format(label=label))


@router.message(F.document, _is_admin_csv_upload)
async def handle_uncaptioned_admin_csv(
    message: Message,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    """Handle uncaptioned ``.csv`` uploads from admins in ``admin`` mode."""
    armed = _pending_csv_imports.pop(auth.telegram_id, None)
    if armed is not None:
        raw = await _download_csv_bytes(message)
        if raw is None:
            return
        try:
            label, result = await _run_csv_import(armed, auth, batch_service, raw)
        except CartPilotError as exc:
            await message.answer(html.escape(exc.message))
            return
        await message.answer(_format_import_report(label, result))
        return

    raw = await _download_csv_bytes(message)
    if raw is None:
        return
    detected = detect_csv_table(raw)
    if detected in ("categories", "attrs", "products"):
        detected_table: CsvTable | None = detected  # type: ignore[assignment]
        prompt = msg.CSV_DETECTED_PROMPT.format(label=_TABLE_LABELS[detected])
    else:
        detected_table = None
        prompt = msg.CSV_UNKNOWN_PROMPT
    await message.reply(prompt, reply_markup=build_csv_import_confirm_keyboard(detected_table))


@router.callback_query(CsvImportConfirmCallback.filter())
async def handle_csv_confirm_callback(
    callback: CallbackQuery,
    callback_data: CsvImportConfirmCallback,
    auth: AuthContext,
    batch_service: BatchImportExportService,
) -> None:
    if callback_data.table == "cancel":
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(msg.CSV_IMPORT_CANCELLED, reply_markup=None)
            except Exception:
                logger.debug("Could not edit cancelled CSV confirm message", exc_info=True)
        await callback.answer(msg.CANCELLED_TOAST)
        return

    table = callback_data.table
    required = (
        Permission.MANAGE_PRODUCTS if table == "products" else Permission.MANAGE_CATEGORIES
    )
    if not auth.has_permission(required):
        await callback.answer(_DENIED_MESSAGE, show_alert=True)
        return

    original = (
        callback.message.reply_to_message if isinstance(callback.message, Message) else None
    )
    if original is None or original.document is None:
        await callback.answer(msg.CSV_ORIGINAL_MISSING, show_alert=True)
        return

    raw = await _download_csv_bytes(original)
    if raw is None:
        await callback.answer(msg.CSV_DOWNLOAD_FAILED, show_alert=True)
        return

    try:
        label, result = await _run_csv_import(table, auth, batch_service, raw)
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        return

    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                _format_import_report(label, result),
                reply_markup=None,
            )
        except Exception:
            logger.debug("Could not update CSV import report message", exc_info=True)
    await callback.answer(msg.CSV_IMPORT_FINISHED_TOAST.format(label=_TABLE_LABELS[table]))
