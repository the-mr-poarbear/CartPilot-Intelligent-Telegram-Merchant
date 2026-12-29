from decimal import Decimal

import pytest

from app.core.exceptions import AuthorizationError
from app.models.enums import OrderState, UserRole
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.schemas.order import OrderCreate, OrderItemInput
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService


async def test_sales_report_uses_sql_aggregates_and_excludes_unpaid_cancelled(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    await auth_service.ensure_owner_exists(520001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=520001, firstname="Owner")
    alice = await auth_service.authenticate_telegram_user(telegram_id=520002, firstname="Alice")
    await auth_service.add_admin(owner, target_telegram_id=520003, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(telegram_id=520003, firstname="Sup")

    cat = await catalog_service.add_category(owner, CategoryCreate(name="Audio"))
    p1 = await catalog_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Headset A", price=Decimal("1000000"), inventory=20),
    )
    p2 = await catalog_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Headset B", price=Decimal("500000"), inventory=20),
    )

    # Order 1: confirmed (2 * 1,000,000 = 2,000,000)
    o1 = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=p1.id, quantity=2)],
            address="Addr 1",
            phone_number="+989120000001",
        ),
    )
    await order_service.change_order_status(owner, o1.id, OrderState.PAYMENT_SUBMITTED)
    await order_service.change_order_status(owner, o1.id, OrderState.CONFIRMED)

    # Order 2: shipped (1 * 500,000 = 500,000)
    o2 = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=p2.id, quantity=1)],
            address="Addr 2",
            phone_number="+989120000002",
        ),
    )
    await order_service.change_order_status(owner, o2.id, OrderState.PAYMENT_SUBMITTED)
    await order_service.change_order_status(owner, o2.id, OrderState.CONFIRMED)
    await order_service.change_order_status(owner, o2.id, OrderState.PROCESSING)
    await order_service.change_order_status(owner, o2.id, OrderState.SHIPPED)

    # Order 3: awaiting_payment (excluded from revenue)
    await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=p1.id, quantity=5)],
            address="Addr 3",
            phone_number="+989120000003",
        ),
    )

    # Order 4: cancelled (excluded from revenue)
    o4 = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=p2.id, quantity=3)],
            address="Addr 4",
            phone_number="+989120000004",
        ),
    )
    await order_service.change_order_status(owner, o4.id, OrderState.CANCELLED)

    # Support & customer cannot view sales reports
    with pytest.raises(AuthorizationError):
        await order_service.get_sales_report(support)
    with pytest.raises(AuthorizationError):
        await order_service.get_sales_report(alice)

    report = await order_service.get_sales_report(owner)
    assert report.total_orders == 4
    assert report.revenue_orders == 2
    assert report.total_revenue == Decimal("2500000.00")
    assert report.orders_by_state["confirmed"] == 1
    assert report.orders_by_state["shipped"] == 1
    assert report.orders_by_state["awaiting_payment"] == 1
    assert report.orders_by_state["cancelled"] == 1
    assert report.top_products[0].product_id == p1.id
    assert report.top_products[0].units_sold == 2
