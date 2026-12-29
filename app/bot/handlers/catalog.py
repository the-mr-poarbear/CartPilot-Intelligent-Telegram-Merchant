import html
from decimal import Decimal, InvalidOperation

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from pydantic import ValidationError as PydanticValidationError

from app.agents.customer.agent import CustomerAgent
from app.bot.filters.role import HasPermissionFilter
from app.bot.keyboards.pagination import build_pagination_keyboard
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.models.enums import CategoryArgDataType
from app.schemas.catalog import (
    CategoryArgCreate,
    CategoryCreate,
    InventoryOperation,
    InventoryUpdate,
    ProductCreate,
    ProductRead,
    ProductSearchFilters,
)
from app.schemas.user import AuthContext
from app.services.catalog_service import CatalogService

router = Router(name="catalog")

_DENIED_MESSAGE = "You do not have permission to perform this action."


def _parse_positive_int(raw: str) -> int | None:
    cleaned = raw.strip()
    if not cleaned.isdigit():
        return None
    val = int(cleaned)
    return val if val > 0 else None


def _parse_non_negative_int(raw: str) -> int | None:
    cleaned = raw.strip()
    if not cleaned.isdigit():
        return None
    return int(cleaned)


def _parse_bool_flag(raw: str, default: bool = False) -> bool | None:
    cleaned = raw.strip().lower()
    if not cleaned:
        return default
    if "=" in cleaned:
        cleaned = cleaned.split("=", 1)[1].strip()
    if cleaned in ("true", "1", "yes", "y"):
        return True
    if cleaned in ("false", "0", "no", "n"):
        return False
    return None


def _format_price(price: Decimal) -> str:
    return f"{price:,.0f}" if price == int(price) else f"{price:,.2f}"


def _format_product_card(product: ProductRead) -> str:
    status_tag = "" if product.is_active else " <i>[archived]</i>"
    lines = [
        f"<b>#{product.id} {html.escape(product.name)}</b>{status_tag}",
        f"Category: {html.escape(product.category_name)} (ID: <code>{product.category_id}</code>)",
        f"Price: <code>{_format_price(product.price)}</code> | "
        f"Stock: <code>{product.inventory}</code>",
    ]
    if product.description:
        lines.append(f"Description: {html.escape(product.description)}")
    if product.attributes:
        lines.append("<b>Attributes:</b>")
        for attr in product.attributes:
            unit_part = f" {html.escape(attr.unit)}" if attr.unit else ""
            lines.append(
                f"• {html.escape(attr.arg_name)}: "
                f"<code>{html.escape(attr.arg_value)}</code>{unit_part}"
            )
    if product.media_items:
        lines.append(f"Media items: <code>{len(product.media_items)}</code>")
    return "\n".join(lines)


# --- Public / Customer Catalog Commands ---


@router.message(Command("categories"))
async def cmd_categories(
    message: Message,
    command: CommandObject,
    catalog_service: CatalogService,
) -> None:
    """List top-level categories or child categories of a parent ID."""
    parent_id: int | None = None
    raw_args = (command.args or "").strip()
    if raw_args:
        parent_id = _parse_positive_int(raw_args)
        if parent_id is None:
            await message.answer("Usage: <code>/categories [parent_id]</code>")
            return

    categories = await catalog_service.get_categories(parent_id=parent_id)
    if not categories:
        if parent_id is not None:
            await message.answer(f"No subcategories found under category <code>{parent_id}</code>.")
        else:
            await message.answer("No categories found yet.")
        return

    header = (
        f"<b>Subcategories of #{parent_id}</b>" if parent_id is not None else "<b>Categories</b>"
    )
    lines = [header]
    for cat in categories:
        desc = f" — {html.escape(cat.description)}" if cat.description else ""
        lines.append(f"• <code>#{cat.id}</code> <b>{html.escape(cat.name)}</b>{desc}")
    await message.answer("\n".join(lines))


@router.message(Command("category"))
async def cmd_category(
    message: Message,
    command: CommandObject,
    catalog_service: CatalogService,
) -> None:
    """Show details and dynamic attributes for a category."""
    raw_args = (command.args or "").strip()
    category_id = _parse_positive_int(raw_args) if raw_args else None
    if category_id is None:
        await message.answer("Usage: <code>/category &lt;category_id&gt;</code>")
        return

    try:
        detail = await catalog_service.get_category_details(category_id)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    lines = [f"<b>Category #{detail.id}: {html.escape(detail.name)}</b>"]
    if detail.parent_id is not None:
        lines.append(f"Parent ID: <code>{detail.parent_id}</code>")
    if detail.description:
        lines.append(html.escape(detail.description))

    if detail.attributes:
        lines.append("\n<b>Attributes:</b>")
        for attr in detail.attributes:
            flags = []
            if attr.is_required:
                flags.append("required")
            if attr.is_filterable:
                flags.append("filterable")
            flags_str = f" [{', '.join(flags)}]" if flags else ""
            unit_str = f" ({html.escape(attr.unit)})" if attr.unit else ""
            allowed_str = (
                f" | allowed: {html.escape(', '.join(map(str, attr.allowed_values)))}"
                if attr.allowed_values
                else ""
            )
            lines.append(
                f"• <code>{html.escape(attr.arg_name)}</code>: "
                f"{attr.data_type.value}{unit_str}{flags_str}{allowed_str}"
            )
    else:
        lines.append("\n<i>No custom attributes defined yet.</i>")

    await message.answer("\n".join(lines))


@router.message(Command("products"))
async def cmd_products(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """List or search active products by optional keyword with pagination buttons."""
    keyword = (command.args or "").strip() or None
    page_limit = 5
    try:
        raw_products = await catalog_service.find_products(
            ProductSearchFilters(keyword=keyword, limit=page_limit + 1, offset=0),
            actor=auth,
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    has_more = len(raw_products) > page_limit
    products = raw_products[:page_limit]
    if not products:
        msg = (
            f"No products matched <code>{html.escape(keyword)}</code>."
            if keyword
            else "No active products found yet."
        )
        await message.answer(msg)
        return

    if customer_agent is not None:
        criteria = {"keyword": keyword} if keyword else {}
        await customer_agent.update_state_values(
            auth.telegram_id,
            {
                "search_criteria": criteria,
                "last_search_results": [
                    {
                        "rank": idx,
                        "product_id": p.id,
                        "name": p.name,
                        "price": str(p.price),
                        "inventory": p.inventory,
                        "category": p.category_name,
                    }
                    for idx, p in enumerate(products, start=1)
                ],
                "last_pagination": {
                    "resource": "c_products",
                    "offset": 0,
                    "limit": page_limit,
                    "has_more": has_more,
                },
            },
        )

    header = (
        f"<b>Search results for “{html.escape(keyword)}” — Page 1</b>"
        if keyword
        else "<b>Products — Page 1</b>"
    )
    lines = [header]
    for idx, p in enumerate(products, start=1):
        lines.append(
            f"{idx}. <code>#{p.id}</code> <b>{html.escape(p.name)}</b> — "
            f"<code>{_format_price(p.price)}</code> (stock: {p.inventory})"
        )
    lines.append("\nUse <code>/product &lt;id&gt;</code> for details.")
    keyboard = build_pagination_keyboard(
        resource="c_products",
        offset=0,
        limit=page_limit,
        has_more=has_more,
    )
    await message.answer("\n".join(lines), reply_markup=keyboard)


@router.message(Command("product"))
async def cmd_product(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Show full details for a single product."""
    raw_args = (command.args or "").strip()
    product_id = _parse_positive_int(raw_args) if raw_args else None
    if product_id is None:
        await message.answer("Usage: <code>/product &lt;product_id&gt;</code>")
        return

    try:
        product = await catalog_service.get_product(product_id, actor=auth)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await message.answer(_format_product_card(product))


# --- Admin Catalog Commands ---


@router.message(Command("addcategory"), HasPermissionFilter(Permission.MANAGE_CATEGORIES))
async def cmd_addcategory(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Create a category: ``/addcategory name | [description] | [parent_id]``."""
    raw = (command.args or "").strip()
    if not raw:
        await message.answer(
            "Usage: <code>/addcategory &lt;name&gt; | [description] | [parent_id]</code>"
        )
        return

    parts = [p.strip() for p in raw.split("|")]
    name = parts[0]
    description = parts[1] if len(parts) >= 2 else ""
    parent_id: int | None = None
    if len(parts) >= 3 and parts[2]:
        parent_id = _parse_positive_int(parts[2])
        if parent_id is None:
            await message.answer("parent_id must be a positive integer.")
            return

    try:
        category = await catalog_service.add_category(
            auth,
            CategoryCreate(name=name, description=description, parent_id=parent_id),
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    await message.answer(
        f"Created category <code>#{category.id}</code> <b>{html.escape(category.name)}</b>."
    )


@router.message(Command("addcategory"))
async def cmd_addcategory_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("addattr"), HasPermissionFilter(Permission.MANAGE_CATEGORIES))
async def cmd_addattr(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Add dynamic attribute to a category.

    Format:
    ``/addattr category_id | arg_name | type | [required] | [filterable] | [unit] | [v1,v2]``
    """
    raw = (command.args or "").strip()
    parts = [p.strip() for p in raw.split("|")] if raw else []
    if len(parts) < 3:
        await message.answer(
            "Usage: <code>/addattr &lt;category_id&gt; | &lt;arg_name&gt; | "
            "&lt;string|integer|decimal|boolean&gt; | [required=true|false] | "
            "[filterable=true|false] | [unit] | [val1,val2,...]</code>"
        )
        return

    category_id = _parse_positive_int(parts[0])
    if category_id is None:
        await message.answer("category_id must be a positive integer.")
        return

    arg_name = parts[1]
    try:
        data_type = CategoryArgDataType(parts[2].lower())
    except ValueError:
        await message.answer("Invalid type. Allowed: string, integer, decimal, boolean.")
        return

    is_required = _parse_bool_flag(parts[3], False) if len(parts) >= 4 else False
    is_filterable = _parse_bool_flag(parts[4], False) if len(parts) >= 5 else False
    if is_required is None or is_filterable is None:
        await message.answer("required and filterable flags must be true or false.")
        return

    unit = parts[5] if len(parts) >= 6 and parts[5] else None
    allowed_values = (
        [v.strip() for v in parts[6].split(",") if v.strip()]
        if len(parts) >= 7 and parts[6]
        else None
    )

    try:
        attr = await catalog_service.add_category_attribute(
            auth,
            CategoryArgCreate(
                category_id=category_id,
                arg_name=arg_name,
                data_type=data_type,
                is_required=is_required,
                is_filterable=is_filterable,
                unit=unit,
                allowed_values=allowed_values,
            ),
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    await message.answer(
        f"Added attribute <code>{html.escape(attr.arg_name)}</code> ({attr.data_type.value}) "
        f"to category <code>#{attr.category_id}</code>."
    )


@router.message(Command("addattr"))
async def cmd_addattr_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("addproduct"), HasPermissionFilter(Permission.MANAGE_PRODUCTS))
async def cmd_addproduct(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Create a product with optional dynamic attributes.

    Format:
    ``/addproduct category_id | name | price | inventory | [description] | [k1=v1,k2=v2]``
    """
    raw = (command.args or "").strip()
    parts = [p.strip() for p in raw.split("|")] if raw else []
    if len(parts) < 4:
        await message.answer(
            "Usage: <code>/addproduct &lt;category_id&gt; | &lt;name&gt; | &lt;price&gt; | "
            "&lt;inventory&gt; | [description] | [key=val,key2=val2]</code>"
        )
        return

    category_id = _parse_positive_int(parts[0])
    if category_id is None:
        await message.answer("category_id must be a positive integer.")
        return

    name = parts[1]
    try:
        price = Decimal(parts[2].replace(",", ""))
    except InvalidOperation:
        await message.answer("price must be a valid number.")
        return

    inventory = _parse_non_negative_int(parts[3])
    if inventory is None:
        await message.answer("inventory must be a non-negative integer.")
        return

    description = parts[4] if len(parts) >= 5 else ""
    attributes: dict[str, str] = {}
    if len(parts) >= 6 and parts[5]:
        for pair in parts[5].split(","):
            if "=" not in pair:
                await message.answer(
                    f"Invalid attribute pair <code>{html.escape(pair)}</code>. Use key=value."
                )
                return
            k, v = pair.split("=", 1)
            attributes[k.strip()] = v.strip()

    try:
        product = await catalog_service.create_product(
            auth,
            ProductCreate(
                category_id=category_id,
                name=name,
                price=price,
                inventory=inventory,
                description=description,
                attributes=attributes,
            ),
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    await message.answer("Product created!\n\n" + _format_product_card(product))


@router.message(Command("addproduct"))
async def cmd_addproduct_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("setstock"), HasPermissionFilter(Permission.MANAGE_INVENTORY))
async def cmd_setstock(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Adjust inventory: ``/setstock product_id set|increase|decrease quantity``."""
    args = (command.args or "").split()
    if len(args) != 3:
        await message.answer(
            "Usage: <code>/setstock &lt;product_id&gt; &lt;set|increase|decrease&gt; "
            "&lt;quantity&gt;</code>"
        )
        return

    product_id = _parse_positive_int(args[0])
    if product_id is None:
        await message.answer("product_id must be a positive integer.")
        return

    try:
        operation = InventoryOperation(args[1].lower())
    except ValueError:
        await message.answer("Invalid operation. Allowed: set, increase, decrease.")
        return

    quantity = _parse_non_negative_int(args[2])
    if quantity is None:
        await message.answer("quantity must be a non-negative integer.")
        return

    try:
        product = await catalog_service.update_inventory(
            auth,
            product_id,
            InventoryUpdate(operation=operation, quantity=quantity),
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    await message.answer(
        f"Updated stock for <b>{html.escape(product.name)}</b> (#{product.id}) "
        f"to <code>{product.inventory}</code>."
    )


@router.message(Command("setstock"))
async def cmd_setstock_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("archiveproduct"), HasPermissionFilter(Permission.MANAGE_PRODUCTS))
async def cmd_archiveproduct(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    catalog_service: CatalogService,
) -> None:
    """Archive a product (soft-deactivate)."""
    raw_args = (command.args or "").strip()
    product_id = _parse_positive_int(raw_args) if raw_args else None
    if product_id is None:
        await message.answer("Usage: <code>/archiveproduct &lt;product_id&gt;</code>")
        return

    try:
        product = await catalog_service.archive_product(auth, product_id)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await message.answer(
        f"Archived product <code>#{product.id}</code> <b>{html.escape(product.name)}</b>."
    )


@router.message(Command("archiveproduct"))
async def cmd_archiveproduct_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)
