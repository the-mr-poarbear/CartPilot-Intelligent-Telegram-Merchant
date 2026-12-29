import html
import io
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, Message

from app.bot.filters.role import HasPermissionFilter
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.schemas.user import AuthContext
from app.services.batch_import_service import (
    CSV_TEMPLATES,
    BatchImportExportService,
    BatchImportResult,
)

logger = logging.getLogger(__name__)
router = Router(name="catalog_io")

_DENIED_MESSAGE = "You do not have permission to perform this action."
_MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB


def _format_import_report(label: str, result: BatchImportResult) -> str:
    lines = [
        f"<b>{html.escape(label)} Complete</b>",
        f"Created: <code>{result.created}</code> | "
        f"Updated: <code>{result.updated}</code> | "
        f"Failed: <code>{len(result.errors)}</code>",
    ]
    if result.errors:
        lines.append("\n<b>Row errors:</b>")
        for err in result.errors[:15]:
            lines.append(f"• Row {err.row}: {html.escape(err.message)}")
        if len(result.errors) > 15:
            lines.append(f"<i>...and {len(result.errors) - 15} more error(s).</i>")
    return "\n".join(lines)


async def _download_csv_bytes(message: Message) -> bytes | None:
    doc = message.document
    if doc is None or message.bot is None:
        return None
    if doc.file_size and doc.file_size > _MAX_CSV_BYTES:
        await message.answer("CSV file is too large. Maximum allowed size is 2 MB.")
        return None

    buf = io.BytesIO()
    await message.bot.download(doc, destination=buf)
    return buf.getvalue()


@router.message(Command("csvtemplate"), HasPermissionFilter(Permission.MANAGE_PRODUCTS))
async def cmd_csvtemplate(message: Message, command: CommandObject) -> None:
    """Send a ready-to-fill CSV template file for categories, attrs, or products."""
    kind = (command.args or "").strip().lower()
    if kind not in CSV_TEMPLATES:
        await message.answer(
            "Usage: <code>/csvtemplate &lt;categories|attrs|products&gt;</code>"
        )
        return

    data = CSV_TEMPLATES[kind].encode("utf-8-sig")
    await message.answer_document(
        BufferedInputFile(data, filename=f"{kind}_template.csv"),
        caption=(
            f"Template for <code>{kind}</code>. Leave <code>id</code> blank to create new rows, "
            "or fill in an existing <code>id</code> to update."
        ),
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
        caption=(
            "Categories export (edit and re-upload with caption <code>/importcategories</code>)."
        ),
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
        caption="Attributes export (edit and re-upload with caption <code>/importattrs</code>).",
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
        caption="Products export (edit and re-upload with caption <code>/importproducts</code>).",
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
