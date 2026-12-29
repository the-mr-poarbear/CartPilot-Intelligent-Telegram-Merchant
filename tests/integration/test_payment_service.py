from decimal import Decimal

import pytest

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    InvalidStateTransitionError,
)
from app.models.enums import OrderState, PaymentStatus, UserRole
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.schemas.order import OrderCreate, OrderItemInput
from app.schemas.payment import PaymentAttachmentType, PaymentSubmitInput
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


async def _setup_order(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
):  # type: ignore[no-untyped-def]
    await auth_service.ensure_owner_exists(600001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=600001, firstname="Owner")
    alice = await auth_service.authenticate_telegram_user(telegram_id=600002, firstname="Alice")
    bob = await auth_service.authenticate_telegram_user(telegram_id=600003, firstname="Bob")
    await auth_service.add_admin(owner, target_telegram_id=600004, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(telegram_id=600004, firstname="Sup")

    cat = await catalog_service.add_category(owner, CategoryCreate(name="Audio"))
    product = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="Studio Cans",
            price=Decimal("1500000.00"),
            inventory=10,
        ),
    )
    order = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=product.id, quantity=2)],
            address="Tehran, Valiasr St.",
            phone_number="+989120001122",
        ),
    )
    return owner, support, alice, bob, order


async def test_submit_text_and_photo_payments_with_reject_retry_and_approve(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    owner, support, alice, bob, order = await _setup_order(
        auth_service, catalog_service, order_service
    )

    # Bob cannot submit payment proof for Alice's order
    with pytest.raises(AuthorizationError):
        await payment_service.submit_payment_proof(
            bob,
            PaymentSubmitInput(
                order_id=order.id,
                attachment="TXN-FAKE",
                attachment_type=PaymentAttachmentType.TEXT,
            ),
        )

    # Attempt 1: Alice submits TEXT tracking code (stays pending, NOT auto-approved)
    p1 = await payment_service.submit_payment_proof(
        alice,
        PaymentSubmitInput(
            order_id=order.id,
            attachment="REF-123456789",
            attachment_type=PaymentAttachmentType.TEXT,
        ),
    )
    assert p1.status == PaymentStatus.PENDING
    assert p1.amount == Decimal("3000000.00")
    assert p1.attachments[0].attachment_type == "text"
    assert (await order_service.get_order(alice, order.id)).state == OrderState.PAYMENT_SUBMITTED

    # Duplicate submission while already payment_submitted is rejected
    with pytest.raises(InvalidStateTransitionError):
        await payment_service.submit_payment_proof(
            alice,
            PaymentSubmitInput(
                order_id=order.id,
                attachment="REF-SECOND",
                attachment_type=PaymentAttachmentType.TEXT,
            ),
        )

    # Customer and support cannot approve or reject payments
    with pytest.raises(AuthorizationError):
        await payment_service.approve_payment(alice, p1.id)
    with pytest.raises(AuthorizationError):
        await payment_service.approve_payment(support, p1.id)
    with pytest.raises(AuthorizationError):
        await payment_service.reject_payment(support, p1.id)

    # Owner rejects attempt 1 -> order returns to awaiting_payment
    rej = await payment_service.reject_payment(owner, p1.id, reason="Unclear reference")
    assert rej.payment.status == PaymentStatus.REJECTED
    assert rej.payment.verified_by == owner.user_id
    assert rej.payment.verified_at is not None
    assert rej.order_state == OrderState.AWAITING_PAYMENT

    # Replay decision on rejected payment fails safely
    with pytest.raises(ConflictError):
        await payment_service.approve_payment(owner, p1.id)

    # Attempt 2: Alice retries with a PHOTO receipt
    p2 = await payment_service.submit_payment_proof(
        alice,
        PaymentSubmitInput(
            order_id=order.id,
            attachment="tg_photo_file_id_999",
            attachment_type=PaymentAttachmentType.PHOTO,
        ),
    )
    assert p2.id != p1.id
    assert p2.attachments[0].attachment_type == "photo"

    # Owner approves attempt 2 -> order becomes confirmed
    app_res = await payment_service.approve_payment(owner, p2.id)
    assert app_res.payment.status == PaymentStatus.APPROVED
    assert app_res.payment.verified_by == owner.user_id
    assert app_res.payment.verified_at is not None
    assert app_res.order_state == OrderState.CONFIRMED
    assert app_res.customer_telegram_id == alice.telegram_id

    # Double approval rejected
    with pytest.raises(ConflictError):
        await payment_service.approve_payment(owner, p2.id)
