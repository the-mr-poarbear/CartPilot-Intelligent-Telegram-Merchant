import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.exceptions import CartPilotError, ValidationError
from app.core.permissions import Permission
from app.models.enums import CategoryArgDataType
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.catalog import (
    CategoryArgCreate,
    CategoryArgUpdate,
    CategoryCreate,
    CategoryUpdate,
    InventoryOperation,
    InventoryUpdate,
    ProductCreate,
    ProductSearchFilters,
    ProductUpdate,
)
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService

CSV_TEMPLATES: dict[str, str] = {
    "categories": (
        "id,name,description,parent_id\n"
        ",Audio,Headphones and earbuds,\n"
        ",Wireless,Wireless audio gear,1\n"
    ),
    "attrs": (
        "id,category_id,arg_name,data_type,is_required,is_filterable,unit,allowed_values\n"
        ",1,noise_cancellation,boolean,true,true,,\n"
        ",1,color,string,false,true,,black|white|silver\n"
        ",1,driver_size,integer,false,true,mm,\n"
    ),
    "products": (
        "id,category_id,name,description,price,inventory,is_active,attr:noise_cancellation,attr:color\n"
        ",1,Pilot Buds,Wireless ANC earbuds,2500000,10,true,true,black\n"
    ),
}


@dataclass
class BatchRowError:
    row: int
    message: str


@dataclass
class BatchImportResult:
    created: int = 0
    updated: int = 0
    errors: list[BatchRowError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "created": self.created,
            "updated": self.updated,
            "failed": len(self.errors),
            "errors": [{"row": e.row, "error": e.message} for e in self.errors],
        }


def _parse_bool(raw: str | None, *, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().lower()
    if lowered in ("true", "1", "yes", "y"):
        return True
    if lowered in ("false", "0", "no", "n"):
        return False
    raise ValidationError(f"Invalid boolean value '{raw}'. Use true or false.")


def _parse_optional_int(raw: str | None, field_name: str) -> int | None:
    if raw is None or not raw.strip():
        return None
    text = raw.strip()
    if not text.isdigit() or int(text) <= 0:
        raise ValidationError(f"'{field_name}' must be a positive integer.")
    return int(text)


def _parse_non_negative_int(raw: str | None, field_name: str) -> int:
    if raw is None or not raw.strip():
        raise ValidationError(f"'{field_name}' is required.")
    text = raw.strip()
    if not text.isdigit():
        raise ValidationError(f"'{field_name}' must be a non-negative integer.")
    return int(text)


def _parse_decimal(raw: str | None, field_name: str) -> Decimal:
    if raw is None or not raw.strip():
        raise ValidationError(f"'{field_name}' is required.")
    cleaned = raw.strip().replace(",", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValidationError(f"'{field_name}' must be a valid number.") from exc
    if value < 0:
        raise ValidationError(f"'{field_name}' cannot be negative.")
    return value


def detect_csv_table(raw_bytes: bytes) -> str | None:
    """Infer CSV target table (``categories``, ``attrs``, or ``products``) from its headers."""
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    reader = csv.reader(io.StringIO(text))
    headers = next(reader, None)
    if not headers:
        return None
    cols = {h.strip().lower() for h in headers if h}
    if {"arg_name", "data_type"} <= cols:
        return "attrs"
    if {"price", "inventory"} <= cols:
        return "products"
    if "name" in cols and ("parent_id" in cols or "description" in cols):
        return "categories"
    return None


def _decode_csv(raw_bytes: bytes) -> csv.DictReader[str]:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationError("CSV file is empty or missing a header row.")
    return reader


def _format_plain_decimal(value: Decimal) -> str:
    """Format Decimal as a plain string without scientific notation or redundant .00."""
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _encode_csv(fieldnames: list[str], rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    # UTF-8-SIG adds BOM so Microsoft Excel renders Persian/Unicode characters correctly.
    return buf.getvalue().encode("utf-8-sig")


def _parse_allowed_values(raw: str | None) -> list[str] | None:
    if raw is None or not raw.strip():
        return None
    sep = "|" if "|" in raw else ","
    items = [v.strip() for v in raw.split(sep) if v.strip()]
    return items or None


class BatchImportExportService:
    """Round-trip CSV import/export (upsert by ``id``) and bulk catalog operations."""

    def __init__(
        self,
        catalog_service: CatalogService,
        category_repository: CategoryRepository,
        product_repository: ProductRepository,
    ) -> None:
        self._catalog = catalog_service
        self._categories = category_repository
        self._products = product_repository

    # --- Exports (UTF-8-SIG for Excel compatibility) ---

    async def export_categories_csv(self, actor: AuthContext) -> bytes:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        categories = await self._categories.list_all()
        rows = [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "parent_id": c.parent_id if c.parent_id is not None else "",
            }
            for c in categories
        ]
        return _encode_csv(["id", "name", "description", "parent_id"], rows)

    async def export_attributes_csv(self, actor: AuthContext) -> bytes:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        categories = await self._categories.list_all()
        rows: list[dict[str, Any]] = []
        for cat in categories:
            attrs = await self._categories.list_attributes(cat.id)
            for a in attrs:
                allowed = "|".join(map(str, a.allowed_values)) if a.allowed_values else ""
                rows.append(
                    {
                        "id": a.id,
                        "category_id": a.category_id,
                        "arg_name": a.arg_name,
                        "data_type": a.data_type.value,
                        "is_required": "true" if a.is_required else "false",
                        "is_filterable": "true" if a.is_filterable else "false",
                        "unit": a.unit or "",
                        "allowed_values": allowed,
                    }
                )
        return _encode_csv(
            [
                "id",
                "category_id",
                "arg_name",
                "data_type",
                "is_required",
                "is_filterable",
                "unit",
                "allowed_values",
            ],
            rows,
        )

    async def export_products_csv(self, actor: AuthContext) -> bytes:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        all_products = await self._catalog.find_products(
            ProductSearchFilters(include_inactive=True, limit=50, offset=0),
            actor=actor,
        )
        # Fetch additional pages if more than 50 products exist.
        offset = 50
        while len(all_products) == offset:
            page = await self._catalog.find_products(
                ProductSearchFilters(include_inactive=True, limit=50, offset=offset),
                actor=actor,
            )
            if not page:
                break
            all_products.extend(page)
            offset += 50

        attr_names = sorted(
            {attr.arg_name for product in all_products for attr in product.attributes}
        )
        base_fields = [
            "id",
            "category_id",
            "name",
            "description",
            "price",
            "inventory",
            "is_active",
        ]
        fieldnames = [*base_fields, *(f"attr:{name}" for name in attr_names)]

        rows: list[dict[str, Any]] = []
        for p in all_products:
            row: dict[str, Any] = {
                "id": p.id,
                "category_id": p.category_id,
                "name": p.name,
                "description": p.description,
                "price": _format_plain_decimal(p.price),
                "inventory": p.inventory,
                "is_active": "true" if p.is_active else "false",
            }
            for attr in p.attributes:
                row[f"attr:{attr.arg_name}"] = attr.arg_value
            rows.append(row)

        return _encode_csv(fieldnames, rows)

    # --- CSV Imports (partial success + exact row errors, upsert by id) ---

    async def import_categories_csv(
        self,
        actor: AuthContext,
        raw_bytes: bytes,
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        reader = _decode_csv(raw_bytes)
        result = BatchImportResult()

        for row_num, row in enumerate(reader, start=2):
            try:
                cat_id = _parse_optional_int(row.get("id"), "id")
                name = (row.get("name") or "").strip()
                description = (row.get("description") or "").strip()
                parent_id = _parse_optional_int(row.get("parent_id"), "parent_id")

                if cat_id is not None:
                    await self._catalog.update_category(
                        actor,
                        cat_id,
                        CategoryUpdate(
                            name=name or None,
                            description=description if "description" in row else None,
                            parent_id=parent_id,
                            clear_parent=(
                                "parent_id" in row and not (row.get("parent_id") or "").strip()
                            ),
                        ),
                    )
                    result.updated += 1
                else:
                    if not name:
                        raise ValidationError("'name' is required for new categories.")
                    await self._catalog.add_category(
                        actor,
                        CategoryCreate(name=name, description=description, parent_id=parent_id),
                    )
                    result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=row_num, message=str(exc)))

        return result

    async def import_attributes_csv(
        self,
        actor: AuthContext,
        raw_bytes: bytes,
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        reader = _decode_csv(raw_bytes)
        result = BatchImportResult()

        for row_num, row in enumerate(reader, start=2):
            try:
                attr_id = _parse_optional_int(row.get("id"), "id")
                raw_type = (row.get("data_type") or "string").strip().lower()
                try:
                    data_type = CategoryArgDataType(raw_type)
                except ValueError as exc:
                    raise ValidationError(f"Invalid data_type '{raw_type}'.") from exc

                is_required = _parse_bool(row.get("is_required"), default=False)
                is_filterable = _parse_bool(row.get("is_filterable"), default=False)
                unit = (row.get("unit") or "").strip() or None
                allowed_values = _parse_allowed_values(row.get("allowed_values"))

                if attr_id is not None:
                    await self._catalog.update_category_attribute(
                        actor,
                        attr_id,
                        CategoryArgUpdate(
                            data_type=data_type,
                            unit=unit,
                            clear_unit=("unit" in row and unit is None),
                            allowed_values=allowed_values,
                            clear_allowed_values=(
                                "allowed_values" in row and allowed_values is None
                            ),
                            is_required=is_required,
                            is_filterable=is_filterable,
                        ),
                    )
                    result.updated += 1
                else:
                    category_id = _parse_optional_int(row.get("category_id"), "category_id")
                    if category_id is None:
                        raise ValidationError("'category_id' is required for new attributes.")
                    arg_name = (row.get("arg_name") or "").strip()
                    if not arg_name:
                        raise ValidationError("'arg_name' is required for new attributes.")
                    await self._catalog.add_category_attribute(
                        actor,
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
                    result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=row_num, message=str(exc)))

        return result

    async def import_products_csv(
        self,
        actor: AuthContext,
        raw_bytes: bytes,
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        reader = _decode_csv(raw_bytes)
        result = BatchImportResult()

        for row_num, row in enumerate(reader, start=2):
            try:
                prod_id = _parse_optional_int(row.get("id"), "id")
                category_id = _parse_optional_int(row.get("category_id"), "category_id")
                name = (row.get("name") or "").strip()
                description = (row.get("description") or "").strip()
                price = _parse_decimal(row.get("price"), "price")
                inventory = _parse_non_negative_int(row.get("inventory"), "inventory")
                is_active = _parse_bool(row.get("is_active"), default=True)

                attributes: dict[str, Any] = {}
                for col, val in row.items():
                    if col and col.startswith("attr:") and val is not None and val.strip():
                        attributes[col[5:].strip()] = val.strip()

                if prod_id is not None:
                    await self._catalog.update_product(
                        actor,
                        prod_id,
                        ProductUpdate(
                            category_id=category_id,
                            name=name or None,
                            description=description if "description" in row else None,
                            price=price,
                            is_active=is_active,
                            attributes=attributes or None,
                        ),
                    )
                    await self._catalog.update_inventory(
                        actor,
                        prod_id,
                        InventoryUpdate(operation=InventoryOperation.SET, quantity=inventory),
                    )
                    result.updated += 1
                else:
                    if category_id is None:
                        raise ValidationError("'category_id' is required for new products.")
                    if not name:
                        raise ValidationError("'name' is required for new products.")
                    await self._catalog.create_product(
                        actor,
                        ProductCreate(
                            category_id=category_id,
                            name=name,
                            description=description,
                            price=price,
                            inventory=inventory,
                            attributes=attributes,
                        ),
                    )
                    result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=row_num, message=str(exc)))

        return result

    # --- Bulk operations for Admin Agent pure-text extraction ---

    async def bulk_add_categories(
        self,
        actor: AuthContext,
        items: list[CategoryCreate],
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        result = BatchImportResult()
        for idx, item in enumerate(items, start=1):
            try:
                await self._catalog.add_category(actor, item)
                result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=idx, message=str(exc)))
        return result

    async def bulk_add_attributes(
        self,
        actor: AuthContext,
        items: list[CategoryArgCreate],
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        result = BatchImportResult()
        for idx, item in enumerate(items, start=1):
            try:
                await self._catalog.add_category_attribute(actor, item)
                result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=idx, message=str(exc)))
        return result

    async def bulk_create_products(
        self,
        actor: AuthContext,
        items: list[ProductCreate],
    ) -> BatchImportResult:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        result = BatchImportResult()
        for idx, item in enumerate(items, start=1):
            try:
                await self._catalog.create_product(actor, item)
                result.created += 1
            except (CartPilotError, ValueError) as exc:
                result.errors.append(BatchRowError(row=idx, message=str(exc)))
        return result
