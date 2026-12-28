from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Category,
    CategoryArgDataType,
    CategoryArgsKeys,
    Order,
    OrderItem,
    OrderState,
    Payment,
    PaymentAttachment,
    PaymentStatus,
    Product,
    ProductsArgs,
    Ticket,
    TicketStatus,
    User,
    UserRole,
)


async def test_unique_telegram_id_enforced(db_session: AsyncSession) -> None:
    db_session.add(User(telegram_id=12345, firstname="A", role=UserRole.CUSTOMER))
    await db_session.flush()

    db_session.add(User(telegram_id=12345, firstname="B", role=UserRole.CUSTOMER))
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_unique_category_arg_and_product_arg_constraints(db_session: AsyncSession) -> None:
    category = Category(name="Audio", description="Headphones and speakers")
    db_session.add(category)
    await db_session.flush()

    arg_key = CategoryArgsKeys(
        category_id=category.id,
        arg_name="noise_cancellation",
        data_type=CategoryArgDataType.BOOLEAN,
        is_filterable=True,
    )
    db_session.add(arg_key)
    await db_session.flush()

    db_session.add(
        CategoryArgsKeys(
            category_id=category.id,
            arg_name="noise_cancellation",
            data_type=CategoryArgDataType.BOOLEAN,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    category = Category(name="Audio2", description="")
    db_session.add(category)
    await db_session.flush()
    arg_key = CategoryArgsKeys(
        category_id=category.id,
        arg_name="color",
        data_type=CategoryArgDataType.STRING,
    )
    product = Product(
        category_id=category.id,
        name="Headset",
        price=Decimal("2500000.00"),
        inventory=10,
    )
    db_session.add_all([arg_key, product])
    await db_session.flush()

    db_session.add(ProductsArgs(product_id=product.id, arg_id=arg_key.id, arg_value="black"))
    await db_session.flush()
    db_session.add(ProductsArgs(product_id=product.id, arg_id=arg_key.id, arg_value="white"))
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_negative_inventory_and_price_rejected(db_session: AsyncSession) -> None:
    category = Category(name="Gaming")
    db_session.add(category)
    await db_session.flush()

    db_session.add(
        Product(
            category_id=category.id,
            name="Bad Stock",
            price=Decimal("100.00"),
            inventory=-1,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    category = Category(name="Gaming2")
    db_session.add(category)
    await db_session.flush()
    db_session.add(
        Product(
            category_id=category.id,
            name="Bad Price",
            price=Decimal("-10.00"),
            inventory=5,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_full_entity_relationships_persist(db_session: AsyncSession) -> None:
    customer = User(telegram_id=880001, firstname="Sara", role=UserRole.CUSTOMER)
    admin = User(telegram_id=880002, firstname="Ali", role=UserRole.ADMIN)
    category = Category(name="Electronics")
    db_session.add_all([customer, admin, category])
    await db_session.flush()

    product = Product(
        category_id=category.id,
        name="Wireless Headset",
        price=Decimal("2500000.00"),
        inventory=5,
    )
    db_session.add(product)
    await db_session.flush()

    order = Order(
        user_id=customer.id,
        state=OrderState.AWAITING_PAYMENT,
        total_cost=Decimal("5000000.00"),
        address="Tehran, Valiasr St.",
        phone_number="+989120000000",
        idempotency_key="order-key-1",
    )
    db_session.add(order)
    await db_session.flush()

    item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name=product.name,
        price_per_item=product.price,
        quantity=2,
    )
    payment = Payment(
        order_id=order.id,
        amount=order.total_cost,
        status=PaymentStatus.PENDING,
    )
    db_session.add_all([item, payment])
    await db_session.flush()

    attachment = PaymentAttachment(
        payment_id=payment.id,
        attachment="tg_file_id_123",
        attachment_type="photo",
    )
    ticket = Ticket(
        user_id=customer.id,
        assigned_admin_id=admin.id,
        order_id=order.id,
        status=TicketStatus.ASSIGNED,
        reason="Need shipping confirmation",
    )
    db_session.add_all([attachment, ticket])
    await db_session.flush()

    assert item.id > 0
    assert attachment.id > 0
    assert ticket.order_id == order.id
