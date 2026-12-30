import logging

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.permissions import Permission
from app.models.catalog import Category, CategoryArgsKeys, Product, ProductMedia
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.catalog import (
    CategoryArgCreate,
    CategoryArgRead,
    CategoryArgUpdate,
    CategoryCreate,
    CategoryDetailRead,
    CategoryRead,
    CategoryUpdate,
    InventoryOperation,
    InventoryUpdate,
    ProductAttributeValueRead,
    ProductCreate,
    ProductMediaCreate,
    ProductMediaRead,
    ProductRead,
    ProductSearchFilters,
    ProductUpdate,
)
from app.schemas.user import AuthContext
from app.services.attribute_validator import (
    normalize_allowed_values,
    validate_attribute_value,
    validate_product_attributes,
)
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


def _to_product_read(product: Product) -> ProductRead:
    attrs = sorted(
        (
            ProductAttributeValueRead(
                arg_id=item.arg_id,
                arg_name=item.attribute_key.arg_name,
                arg_value=item.arg_value,
                data_type=item.attribute_key.data_type,
                unit=item.attribute_key.unit,
            )
            for item in product.attributes
        ),
        key=lambda a: a.arg_name,
    )
    media = [ProductMediaRead.model_validate(m) for m in product.media_items]
    return ProductRead(
        id=product.id,
        category_id=product.category_id,
        category_name=product.category.name,
        name=product.name,
        description=product.description,
        price=product.price,
        inventory=product.inventory,
        is_active=product.is_active,
        attributes=attrs,
        media_items=media,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


class CatalogService:
    """Deterministic catalog management and structured product discovery."""

    def __init__(
        self,
        category_repository: CategoryRepository,
        product_repository: ProductRepository,
    ) -> None:
        self._categories = category_repository
        self._products = product_repository

    # --- Categories ---

    async def _require_category(self, category_id: int) -> Category:
        category = await self._categories.get_by_id(category_id)
        if category is None:
            raise NotFoundError(f"Category {category_id} not found.")
        return category

    async def _require_product(self, product_id: int, *, for_update: bool = False) -> Product:
        product = await self._products.get_by_id(product_id, for_update=for_update)
        if product is None:
            raise NotFoundError(f"Product {product_id} not found.")
        return product

    async def add_category(self, actor: AuthContext, payload: CategoryCreate) -> CategoryRead:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)

        if payload.parent_id is not None:
            await self._require_category(payload.parent_id)

        category = await self._categories.create(
            name=payload.name,
            description=payload.description,
            parent_id=payload.parent_id,
        )
        logger.info(
            "Category created",
            extra={"actor_telegram_id": actor.telegram_id, "category_id": category.id},
        )
        return CategoryRead.model_validate(category)

    async def update_category(
        self,
        actor: AuthContext,
        category_id: int,
        payload: CategoryUpdate,
    ) -> CategoryRead:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        category = await self._require_category(category_id)

        if payload.clear_parent:
            category.parent_id = None
        elif payload.parent_id is not None:
            if payload.parent_id == category_id:
                raise ValidationError("A category cannot be its own parent.")
            await self._require_category(payload.parent_id)
            descendants = set(await self._categories.get_descendant_ids(category_id))
            if payload.parent_id in descendants:
                raise ValidationError("Moving category here would create a cycle.")
            category.parent_id = payload.parent_id

        if payload.name is not None:
            category.name = payload.name
        if payload.description is not None:
            category.description = payload.description

        saved = await self._categories.save(category)
        logger.info(
            "Category updated",
            extra={"actor_telegram_id": actor.telegram_id, "category_id": saved.id},
        )
        return CategoryRead.model_validate(saved)

    async def get_categories(self, parent_id: int | None = None) -> list[CategoryRead]:
        categories = await self._categories.list_categories(parent_id=parent_id)
        return [CategoryRead.model_validate(c) for c in categories]

    async def get_categories_tree(
        self,
        parent_id: int | None = None,
    ) -> list[dict[str, object]]:
        """Return nested categories with cycle-safe ``path`` strings for LLM discovery."""
        if parent_id is not None:
            await self._require_category(parent_id)
            descendant_ids = set(await self._categories.get_descendant_ids(parent_id))
            descendant_ids.discard(parent_id)
        else:
            descendant_ids = None

        all_categories = await self._categories.list_all()
        by_id = {c.id: c for c in all_categories}

        def _build_path(cat_id: int) -> str:
            parts: list[str] = []
            seen: set[int] = set()
            current_id: int | None = cat_id
            while current_id is not None and current_id not in seen:
                node = by_id.get(current_id)
                if node is None:
                    break
                seen.add(current_id)
                parts.append(node.name)
                current_id = node.parent_id
            parts.reverse()
            return " > ".join(parts)

        results: list[dict[str, object]] = []
        for cat in all_categories:
            if descendant_ids is not None and cat.id not in descendant_ids:
                continue
            item = CategoryRead.model_validate(cat).model_dump(mode="json")
            item["path"] = _build_path(cat.id)
            results.append(item)

        results.sort(key=lambda row: str(row["path"]))
        return results

    async def get_category_details(self, category_id: int) -> CategoryDetailRead:
        category = await self._require_category(category_id)
        attrs = await self._categories.list_attributes(category_id)
        return CategoryDetailRead(
            **CategoryRead.model_validate(category).model_dump(),
            attributes=[CategoryArgRead.model_validate(a) for a in attrs],
        )

    # --- Dynamic Category Attributes ---

    async def add_category_attribute(
        self,
        actor: AuthContext,
        payload: CategoryArgCreate,
    ) -> CategoryArgRead:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        await self._require_category(payload.category_id)

        existing = await self._categories.get_attribute_by_name(
            payload.category_id, payload.arg_name
        )
        if existing is not None:
            raise ConflictError(
                f"Attribute '{payload.arg_name}' already exists for category {payload.category_id}."
            )

        normalized_allowed = normalize_allowed_values(
            payload.data_type, payload.allowed_values, payload.arg_name
        )
        attr = await self._categories.create_attribute(
            category_id=payload.category_id,
            arg_name=payload.arg_name,
            data_type=payload.data_type,
            unit=payload.unit,
            allowed_values=normalized_allowed,
            is_required=payload.is_required,
            is_filterable=payload.is_filterable,
        )
        logger.info(
            "Category attribute added",
            extra={
                "actor_telegram_id": actor.telegram_id,
                "category_id": payload.category_id,
                "arg_name": attr.arg_name,
            },
        )
        return CategoryArgRead.model_validate(attr)

    async def update_category_attribute(
        self,
        actor: AuthContext,
        attribute_id: int,
        payload: CategoryArgUpdate,
    ) -> CategoryArgRead:
        AuthService.authorize(actor, Permission.MANAGE_CATEGORIES)
        attr: CategoryArgsKeys | None = await self._categories.get_attribute_by_id(attribute_id)
        if attr is None:
            raise NotFoundError(f"Category attribute {attribute_id} not found.")

        target_type = payload.data_type if payload.data_type is not None else attr.data_type
        attr.data_type = target_type

        if payload.clear_unit:
            attr.unit = None
        elif payload.unit is not None:
            attr.unit = payload.unit.strip() or None

        if payload.clear_allowed_values:
            attr.allowed_values = None
        elif payload.allowed_values is not None:
            attr.allowed_values = normalize_allowed_values(
                target_type, payload.allowed_values, attr.arg_name
            )
        elif payload.data_type is not None and attr.allowed_values is not None:
            # Re-validate existing allowed values against the new data type.
            attr.allowed_values = normalize_allowed_values(
                target_type, attr.allowed_values, attr.arg_name
            )

        if payload.is_required is not None:
            attr.is_required = payload.is_required
        if payload.is_filterable is not None:
            attr.is_filterable = payload.is_filterable

        saved = await self._categories.save_attribute(attr)
        logger.info(
            "Category attribute updated",
            extra={"actor_telegram_id": actor.telegram_id, "attribute_id": saved.id},
        )
        return CategoryArgRead.model_validate(saved)

    async def get_category_attributes(self, category_id: int) -> list[CategoryArgRead]:
        await self._require_category(category_id)
        attrs = await self._categories.list_attributes(category_id)
        return [CategoryArgRead.model_validate(a) for a in attrs]

    async def get_attribute_values(
        self,
        *,
        arg_name: str,
        category_id: int | None = None,
        include_subcategories: bool = True,
        in_stock_only: bool = True,
    ) -> dict[str, object]:
        """Return actual distinct values used by active products for an attribute."""
        normalized_name = arg_name.strip().lower().replace(" ", "_")
        if not normalized_name:
            raise ValidationError("arg_name cannot be empty.")

        category_ids: list[int] | None = None
        if category_id is not None:
            await self._require_category(category_id)
            if include_subcategories:
                category_ids = await self._categories.get_descendant_ids(category_id)
            else:
                category_ids = [category_id]

        keys = await self._categories.list_attributes_by_name(
            normalized_name, category_ids=category_ids
        )
        if not keys:
            raise NotFoundError(f"Attribute '{normalized_name}' not found.")

        arg_ids = [k.id for k in keys]
        values = await self._products.get_distinct_attribute_values(
            arg_ids=arg_ids,
            category_ids=category_ids,
            in_stock_only=in_stock_only,
        )
        first_key = keys[0]
        return {
            "arg_name": normalized_name,
            "data_type": first_key.data_type.value,
            "unit": first_key.unit,
            "allowed_values": first_key.allowed_values,
            "values": values,
            "in_stock_only": in_stock_only,
        }

    # --- Products ---

    async def create_product(self, actor: AuthContext, payload: ProductCreate) -> ProductRead:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        await self._require_category(payload.category_id)

        category_keys = await self._categories.list_attributes(payload.category_id)
        validated_attrs = validate_product_attributes(
            category_keys=category_keys,
            provided=payload.attributes,
            enforce_required=True,
        )

        product = await self._products.create(
            category_id=payload.category_id,
            name=payload.name,
            description=payload.description,
            price=payload.price,
            inventory=payload.inventory,
            attributes=validated_attrs,
        )
        logger.info(
            "Product created",
            extra={"actor_telegram_id": actor.telegram_id, "product_id": product.id},
        )
        return _to_product_read(product)

    async def update_product(
        self,
        actor: AuthContext,
        product_id: int,
        payload: ProductUpdate,
    ) -> ProductRead:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        product = await self._require_product(product_id)

        category_changed = (
            payload.category_id is not None and payload.category_id != product.category_id
        )
        target_category_id = payload.category_id if category_changed else product.category_id

        if category_changed:
            assert target_category_id is not None
            await self._require_category(target_category_id)
            category_keys = await self._categories.list_attributes(target_category_id)
            validated_attrs = validate_product_attributes(
                category_keys=category_keys,
                provided=payload.attributes or {},
                enforce_required=True,
            )
            await self._products.clear_attributes(product)
            product.category_id = target_category_id
            if validated_attrs:
                await self._products.upsert_attributes(product, validated_attrs)
        elif payload.attributes is not None:
            category_keys = await self._categories.list_attributes(product.category_id)
            existing_arg_ids = [item.arg_id for item in product.attributes]
            validated_attrs = validate_product_attributes(
                category_keys=category_keys,
                provided=payload.attributes,
                existing_arg_ids=existing_arg_ids,
                enforce_required=True,
            )
            await self._products.upsert_attributes(product, validated_attrs)

        if payload.name is not None:
            product.name = payload.name
        if payload.description is not None:
            product.description = payload.description
        if payload.price is not None:
            product.price = payload.price
        if payload.is_active is not None:
            product.is_active = payload.is_active

        saved = await self._products.save(product)
        logger.info(
            "Product updated",
            extra={"actor_telegram_id": actor.telegram_id, "product_id": saved.id},
        )
        return _to_product_read(saved)

    async def archive_product(self, actor: AuthContext, product_id: int) -> ProductRead:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        product = await self._require_product(product_id)
        product.is_active = False
        saved = await self._products.save(product)
        logger.info(
            "Product archived",
            extra={"actor_telegram_id": actor.telegram_id, "product_id": saved.id},
        )
        return _to_product_read(saved)

    async def update_inventory(
        self,
        actor: AuthContext,
        product_id: int,
        payload: InventoryUpdate,
    ) -> ProductRead:
        AuthService.authorize(actor, Permission.MANAGE_INVENTORY)
        product = await self._require_product(product_id, for_update=True)

        if payload.operation == InventoryOperation.SET:
            new_inventory = payload.quantity
        elif payload.operation == InventoryOperation.INCREASE:
            if payload.quantity <= 0:
                raise ValidationError("Increase quantity must be greater than zero.")
            new_inventory = product.inventory + payload.quantity
        elif payload.operation == InventoryOperation.DECREASE:
            if payload.quantity <= 0:
                raise ValidationError("Decrease quantity must be greater than zero.")
            new_inventory = product.inventory - payload.quantity
        else:
            raise ValidationError(f"Unsupported inventory operation: {payload.operation}.")

        if new_inventory < 0:
            raise ValidationError(
                f"Insufficient inventory for product {product.id}. "
                f"Current stock: {product.inventory}."
            )

        product.inventory = new_inventory
        saved = await self._products.save(product)
        logger.info(
            "Product inventory updated",
            extra={
                "actor_telegram_id": actor.telegram_id,
                "product_id": saved.id,
                "operation": payload.operation.value,
                "quantity": payload.quantity,
                "new_inventory": saved.inventory,
            },
        )
        return _to_product_read(saved)

    # --- Media ---

    async def add_product_media(
        self,
        actor: AuthContext,
        product_id: int,
        payload: ProductMediaCreate,
    ) -> ProductMediaRead:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        await self._require_product(product_id)
        item = await self._products.add_media(
            product_id=product_id,
            media=payload.media,
            media_type=payload.media_type,
        )
        logger.info(
            "Product media added",
            extra={"actor_telegram_id": actor.telegram_id, "product_id": product_id},
        )
        return ProductMediaRead.model_validate(item)

    async def remove_product_media(
        self,
        actor: AuthContext,
        product_id: int,
        media_id: int,
    ) -> None:
        AuthService.authorize(actor, Permission.MANAGE_PRODUCTS)
        item: ProductMedia | None = await self._products.get_media_by_id(media_id)
        if item is None or item.product_id != product_id:
            raise NotFoundError(f"Media {media_id} not found for product {product_id}.")
        await self._products.delete_media(item)
        logger.info(
            "Product media removed",
            extra={
                "actor_telegram_id": actor.telegram_id,
                "product_id": product_id,
                "media_id": media_id,
            },
        )

    # --- Read & Search ---

    async def get_product(
        self,
        product_id: int,
        *,
        actor: AuthContext | None = None,
    ) -> ProductRead:
        product = await self._require_product(product_id)
        can_view_inactive = actor is not None and actor.has_permission(Permission.MANAGE_PRODUCTS)
        if not product.is_active and not can_view_inactive:
            raise NotFoundError(f"Product {product_id} not found.")
        return _to_product_read(product)

    async def find_products(
        self,
        filters: ProductSearchFilters,
        *,
        actor: AuthContext | None = None,
    ) -> list[ProductRead]:
        if (
            filters.min_price is not None
            and filters.max_price is not None
            and filters.min_price > filters.max_price
        ):
            raise ValidationError("min_price cannot be greater than max_price.")

        include_inactive = False
        if filters.include_inactive:
            if actor is not None and actor.has_permission(Permission.MANAGE_PRODUCTS):
                include_inactive = True
            else:
                raise ValidationError("Only authorized admins can view archived products.")

        category_ids: list[int] | None = None
        if filters.category_id is not None:
            await self._require_category(filters.category_id)
            if filters.include_subcategories:
                category_ids = await self._categories.get_descendant_ids(filters.category_id)
            else:
                category_ids = [filters.category_id]

        attribute_filters: list[tuple[list[int], list[str]]] = []
        for raw_name, raw_value in filters.attributes.items():
            arg_name = raw_name.strip().lower().replace(" ", "_")
            matching_keys = await self._categories.list_attributes_by_name(
                arg_name, category_ids=category_ids
            )
            filterable_keys = [key for key in matching_keys if key.is_filterable]
            if not filterable_keys:
                raise ValidationError(f"Attribute '{arg_name}' is not available for filtering.")

            accepted_ids: list[int] = []
            accepted_values: list[str] = []
            last_error: ValidationError | None = None
            for key in filterable_keys:
                try:
                    normalized = validate_attribute_value(key, raw_value)
                except ValidationError as exc:
                    last_error = exc
                    continue
                accepted_ids.append(key.id)
                if normalized not in accepted_values:
                    accepted_values.append(normalized)

            if not accepted_ids:
                assert last_error is not None
                raise last_error
            attribute_filters.append((accepted_ids, accepted_values))

        products = await self._products.find_products(
            category_ids=category_ids,
            min_price=filters.min_price,
            max_price=filters.max_price,
            keyword=filters.keyword,
            attribute_filters=attribute_filters,
            in_stock_only=filters.in_stock_only,
            include_inactive=include_inactive,
            sort_by=filters.sort_by,
            limit=filters.limit,
            offset=filters.offset,
        )
        return [_to_product_read(p) for p in products]
