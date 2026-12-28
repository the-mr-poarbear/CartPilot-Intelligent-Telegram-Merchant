from decimal import Decimal

import pytest

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.models.enums import CategoryArgDataType, UserRole
from app.schemas.catalog import (
    CategoryArgCreate,
    CategoryArgUpdate,
    CategoryCreate,
    CategoryUpdate,
    InventoryOperation,
    InventoryUpdate,
    ProductCreate,
    ProductMediaCreate,
    ProductSearchFilters,
    ProductSortBy,
    ProductUpdate,
)
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService


async def _make_users(auth_service: AuthService) -> tuple[AuthContext, AuthContext]:
    await auth_service.ensure_owner_exists(111001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=111001, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(
        telegram_id=111002, firstname="Customer"
    )
    return owner, customer


async def test_category_hierarchy_and_cycle_prevention(
    auth_service: AuthService,
    catalog_service: CatalogService,
) -> None:
    owner, customer = await _make_users(auth_service)

    with pytest.raises(AuthorizationError):
        await catalog_service.add_category(customer, CategoryCreate(name="Blocked"))

    root = await catalog_service.add_category(
        owner, CategoryCreate(name="Audio", description="All audio gear")
    )
    child = await catalog_service.add_category(
        owner, CategoryCreate(name="Headphones", parent_id=root.id)
    )

    assert [c.id for c in await catalog_service.get_categories(parent_id=None)] == [root.id]
    assert [c.id for c in await catalog_service.get_categories(parent_id=root.id)] == [child.id]

    # Moving root under its own child must be rejected
    with pytest.raises(ValidationError, match="cycle"):
        await catalog_service.update_category(owner, root.id, CategoryUpdate(parent_id=child.id))

    with pytest.raises(ValidationError, match="own parent"):
        await catalog_service.update_category(owner, root.id, CategoryUpdate(parent_id=root.id))


async def test_dynamic_attributes_and_product_validation(
    auth_service: AuthService,
    catalog_service: CatalogService,
) -> None:
    owner, _ = await _make_users(auth_service)
    headphones = await catalog_service.add_category(owner, CategoryCreate(name="Headphones"))
    laptops = await catalog_service.add_category(owner, CategoryCreate(name="Laptops"))

    anc = await catalog_service.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=headphones.id,
            arg_name="noise_cancellation",
            data_type=CategoryArgDataType.BOOLEAN,
            is_required=True,
            is_filterable=True,
        ),
    )
    await catalog_service.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=headphones.id,
            arg_name="driver_size",
            data_type=CategoryArgDataType.INTEGER,
            unit="mm",
            is_filterable=True,
        ),
    )
    await catalog_service.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=laptops.id,
            arg_name="ram_gb",
            data_type=CategoryArgDataType.INTEGER,
        ),
    )

    # Duplicate attribute name in same category rejected
    with pytest.raises(ConflictError):
        await catalog_service.add_category_attribute(
            owner,
            CategoryArgCreate(
                category_id=headphones.id,
                arg_name="noise_cancellation",
                data_type=CategoryArgDataType.BOOLEAN,
            ),
        )

    # Missing required attribute rejected
    with pytest.raises(ValidationError, match="Missing required"):
        await catalog_service.create_product(
            owner,
            ProductCreate(
                category_id=headphones.id,
                name="Basic Buds",
                price=Decimal("1000000"),
                inventory=10,
            ),
        )

    # Invalid attribute data type rejected
    with pytest.raises(ValidationError, match="boolean"):
        await catalog_service.create_product(
            owner,
            ProductCreate(
                category_id=headphones.id,
                name="Bad Buds",
                price=Decimal("1000000"),
                inventory=10,
                attributes={"noise_cancellation": "sorta"},
            ),
        )

    # Attribute from unrelated category rejected
    with pytest.raises(ValidationError, match="does not belong"):
        await catalog_service.create_product(
            owner,
            ProductCreate(
                category_id=headphones.id,
                name="Mixed Headset",
                price=Decimal("1000000"),
                inventory=10,
                attributes={"noise_cancellation": True, "ram_gb": 16},
            ),
        )

    # Valid product succeeds and can update attributes/units
    product = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=headphones.id,
            name="WH-1000XM",
            price=Decimal("2500000"),
            inventory=50,
            attributes={"noise_cancellation": "yes", "driver_size": 40},
        ),
    )
    assert {a.arg_name: a.arg_value for a in product.attributes} == {
        "driver_size": "40",
        "noise_cancellation": "true",
    }

    updated_attr = await catalog_service.update_category_attribute(
        owner, anc.id, CategoryArgUpdate(is_required=False)
    )
    assert updated_attr.is_required is False


async def test_search_inventory_media_and_archiving(
    auth_service: AuthService,
    catalog_service: CatalogService,
) -> None:
    owner, customer = await _make_users(auth_service)
    audio = await catalog_service.add_category(owner, CategoryCreate(name="Audio"))
    wireless = await catalog_service.add_category(
        owner, CategoryCreate(name="Wireless", parent_id=audio.id)
    )
    await catalog_service.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=wireless.id,
            arg_name="noise_cancellation",
            data_type=CategoryArgDataType.BOOLEAN,
            is_filterable=True,
        ),
    )

    p1 = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=wireless.id,
            name="AirLite Wireless",
            description="Great budget headset",
            price=Decimal("1800000"),
            inventory=10,
            attributes={"noise_cancellation": True},
        ),
    )
    p2 = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=wireless.id,
            name="StudioMax Wireless",
            description="Flagship over-ear",
            price=Decimal("4200000"),
            inventory=0,
            attributes={"noise_cancellation": True},
        ),
    )
    p3 = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=wireless.id,
            name="SportOpen Wireless",
            description="No ANC open ear",
            price=Decimal("1200000"),
            inventory=5,
            attributes={"noise_cancellation": False},
        ),
    )

    # Search under parent category with price range + attribute filter
    found = await catalog_service.find_products(
        ProductSearchFilters(
            category_id=audio.id,
            max_price=Decimal("3000000"),
            keyword="wireless",
            attributes={"noise_cancellation": "true"},
            in_stock_only=True,
            sort_by=ProductSortBy.PRICE_ASC,
        ),
        actor=customer,
    )
    assert [p.id for p in found] == [p1.id]

    # Sort all active by price asc
    sorted_all = await catalog_service.find_products(
        ProductSearchFilters(sort_by=ProductSortBy.PRICE_ASC),
        actor=customer,
    )
    assert [p.id for p in sorted_all] == [p3.id, p1.id, p2.id]

    # Inventory adjustments prevent negative stock & enforce RBAC
    with pytest.raises(AuthorizationError):
        await catalog_service.update_inventory(
            customer,
            p1.id,
            InventoryUpdate(operation=InventoryOperation.INCREASE, quantity=5),
        )
    with pytest.raises(ValidationError, match="Insufficient inventory"):
        await catalog_service.update_inventory(
            owner,
            p1.id,
            InventoryUpdate(operation=InventoryOperation.DECREASE, quantity=99),
        )

    p1 = await catalog_service.update_inventory(
        owner,
        p1.id,
        InventoryUpdate(operation=InventoryOperation.INCREASE, quantity=5),
    )
    assert p1.inventory == 15

    # Media attach & remove
    media = await catalog_service.add_product_media(
        owner, p1.id, ProductMediaCreate(media="tg_photo_abc", media_type="photo")
    )
    loaded = await catalog_service.get_product(p1.id, actor=customer)
    assert len(loaded.media_items) == 1
    await catalog_service.remove_product_media(owner, p1.id, media.id)
    loaded_after = await catalog_service.get_product(p1.id, actor=customer)
    assert loaded_after.media_items == []

    # Archiving hides product from customers, still visible to admins
    await catalog_service.archive_product(owner, p3.id)
    with pytest.raises(NotFoundError):
        await catalog_service.get_product(p3.id, actor=customer)

    admin_view = await catalog_service.find_products(
        ProductSearchFilters(include_inactive=True),
        actor=owner,
    )
    assert p3.id in {p.id for p in admin_view}

    with pytest.raises(ValidationError, match="authorized admins"):
        await catalog_service.find_products(
            ProductSearchFilters(include_inactive=True),
            actor=customer,
        )

    # Support cannot manage products
    await auth_service.add_admin(owner, target_telegram_id=111003, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(telegram_id=111003, firstname="Sup")
    with pytest.raises(AuthorizationError):
        await catalog_service.update_product(support, p1.id, ProductUpdate(name="Nope"))
