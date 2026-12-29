from decimal import Decimal

import pytest

from app.core.exceptions import (
    AuthorizationError,
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)
from app.models.enums import OrderState
from app.schemas.catalog import CategoryCreate, ProductCreate, ProductUpdate
from app.schemas.order import OrderCreate, OrderItemInput
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService


async def _seed_catalog(auth_service: AuthService, catalog_service: CatalogService):  # type: ignore[no-untyped-def]
    await auth_service.ensure_owner_exists(200001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=200001, firstname="Owner")
    alice = await auth_service.authenticate_telegram_user(telegram_id=200002, firstname="Alice")
    bob = await auth_service.authenticate_telegram_user(telegram_id=200003, firstname="Bob")
    cat = await catalog_service.add_category(owner, CategoryCreate(name="Audio"))
    product = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="Pilot Headset",
            price=Decimal("2500000.00"),
            inventory=5,
        ),
    )
    return owner, alice, bob, product


async def test_place_order_uses_db_price_decrements_stock_and_snapshots(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    owner, alice, bob, product = await _seed_catalog(auth_service, catalog_service)

    order = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=product.id, quantity=2)],
            address="Tehran, Jordan St. 10",
            phone_number="+989121111111",
            idempotency_key="idem-alice-1",
        ),
    )

    assert order.state == OrderState.AWAITING_PAYMENT
    assert order.total_cost == Decimal("5000000.00")
    assert order.items[0].product_name == "Pilot Headset"
    assert order.items[0].price_per_item == Decimal("2500000.00")

    # Stock decremented transactionally
    after_stock = await catalog_service.get_product(product.id, actor=owner)
    assert after_stock.inventory == 3

    # Idempotency returns same order without double-decrementing
    duplicate = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=product.id, quantity=2)],
            address="Tehran, Jordan St. 10",
            phone_number="+989121111111",
            idempotency_key="idem-alice-1",
        ),
    )
    assert duplicate.id == order.id
    assert (await catalog_service.get_product(product.id, actor=owner)).inventory == 3

    # Editing product later does NOT alter historical order snapshot
    await catalog_service.update_product(
        owner,
        product.id,
        ProductUpdate(name="Pilot Headset v2", price=Decimal("9999999.00")),
    )
    historical = await order_service.get_order(alice, order.id)
    assert historical.items[0].product_name == "Pilot Headset"
    assert historical.items[0].price_per_item == Decimal("2500000.00")

    # Another customer cannot view Alice's order
    with pytest.raises(AuthorizationError):
        await order_service.get_order(bob, order.id)


async def test_insufficient_stock_and_archived_product_rejected(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    owner, alice, _, product = await _seed_catalog(auth_service, catalog_service)

    with pytest.raises(ValidationError, match="Insufficient stock"):
        await order_service.place_order(
            alice,
            OrderCreate(
                items=[OrderItemInput(product_id=product.id, quantity=99)],
                address="Tehran, St. 1",
                phone_number="+989120000001",
            ),
        )
    # Inventory unchanged after failed attempt
    assert (await catalog_service.get_product(product.id, actor=owner)).inventory == 5

    await catalog_service.archive_product(owner, product.id)
    with pytest.raises(NotFoundError):
        await order_service.place_order(
            alice,
            OrderCreate(
                items=[OrderItemInput(product_id=product.id, quantity=1)],
                address="Tehran, St. 1",
                phone_number="+989120000001",
            ),
        )


async def test_order_state_transitions_are_explicit(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    owner, alice, _, product = await _seed_catalog(auth_service, catalog_service)
    order = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=product.id, quantity=1)],
            address="Tehran, St. 5",
            phone_number="+989120000002",
        ),
    )

    # Customer cannot change order state
    with pytest.raises(AuthorizationError):
        await order_service.change_order_status(alice, order.id, OrderState.CANCELLED)

    # Cannot jump directly from awaiting_payment -> shipped
    with pytest.raises(InvalidStateTransitionError):
        await order_service.change_order_status(owner, order.id, OrderState.SHIPPED)

    # Valid transition works
    updated = await order_service.change_order_status(owner, order.id, OrderState.PAYMENT_SUBMITTED)
    assert updated.state == OrderState.PAYMENT_SUBMITTED
