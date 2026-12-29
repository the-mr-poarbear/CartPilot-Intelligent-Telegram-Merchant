import logging
from datetime import UTC, datetime

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.core.permissions import Permission
from app.models.enums import OrderState, PaymentStatus
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.schemas.payment import PaymentDecisionResult, PaymentRead, PaymentSubmitInput
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class PaymentService:
    """Deterministic payment submission and explicit administrator verification.

    Payment approval and rejection are strictly restricted to authorized admins
    and must never be exposed as autonomous LLM tools.
    """

    def __init__(
        self,
        payment_repository: PaymentRepository,
        order_repository: OrderRepository,
    ) -> None:
        self._payments = payment_repository
        self._orders = order_repository

    async def submit_payment_proof(
        self,
        actor: AuthContext,
        payload: PaymentSubmitInput,
    ) -> PaymentRead:
        """Create a pending payment attempt with photo, document, or text proof."""
        AuthService.authorize(actor, Permission.SUBMIT_PAYMENT)

        order = await self._orders.get_by_id(payload.order_id, for_update=True)
        if order is None:
            raise NotFoundError(f"Order {payload.order_id} not found.")
        if order.user_id != actor.user_id:
            raise AuthorizationError("You can only submit payment proof for your own orders.")
        if order.state != OrderState.AWAITING_PAYMENT:
            raise InvalidStateTransitionError(
                f"Order #{order.id} is currently '{order.state.value}' and cannot accept "
                "a payment receipt right now."
            )

        # Always copy the authoritative amount from the database order record.
        payment = await self._payments.create(
            order_id=order.id,
            amount=order.total_cost,
            attachment=payload.attachment,
            attachment_type=payload.attachment_type.value,
        )
        order.state = OrderState.PAYMENT_SUBMITTED
        await self._orders.save(order)

        logger.info(
            "Payment proof submitted",
            extra={
                "payment_id": payment.id,
                "order_id": order.id,
                "user_id": actor.user_id,
                "attachment_type": payload.attachment_type.value,
            },
        )
        return PaymentRead.model_validate(payment)

    async def get_pending_payments(
        self,
        actor: AuthContext,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[PaymentRead]:
        AuthService.authorize(actor, Permission.VIEW_PAYMENTS)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        payments = await self._payments.list_pending(limit=safe_limit, offset=safe_offset)
        return [PaymentRead.model_validate(p) for p in payments]

    async def get_payment_details(self, actor: AuthContext, payment_id: int) -> PaymentRead:
        AuthService.authorize(actor, Permission.VIEW_PAYMENTS)
        payment = await self._payments.get_by_id(payment_id)
        if payment is None:
            raise NotFoundError(f"Payment {payment_id} not found.")
        return PaymentRead.model_validate(payment)

    async def approve_payment(
        self,
        actor: AuthContext,
        payment_id: int,
    ) -> PaymentDecisionResult:
        """Approve a pending payment transactionally and confirm its order."""
        AuthService.authorize(actor, Permission.VERIFY_PAYMENTS)

        payment = await self._payments.get_by_id(payment_id, for_update=True)
        if payment is None:
            raise NotFoundError(f"Payment {payment_id} not found.")
        if payment.status != PaymentStatus.PENDING:
            raise ConflictError(
                f"Payment #{payment.id} has already been processed ({payment.status.value})."
            )

        order = await self._orders.get_by_id(payment.order_id, for_update=True)
        if order is None:
            raise NotFoundError(f"Order {payment.order_id} not found.")
        if order.state != OrderState.PAYMENT_SUBMITTED:
            raise InvalidStateTransitionError(
                f"Order #{order.id} is in state '{order.state.value}', "
                "expected 'payment_submitted'."
            )

        payment.status = PaymentStatus.APPROVED
        payment.verified_by = actor.user_id
        payment.verified_at = datetime.now(UTC)
        order.state = OrderState.CONFIRMED

        saved_payment = await self._payments.save(payment)
        await self._orders.save(order)

        customer_tg_id = saved_payment.order.user.telegram_id if saved_payment.order.user else None
        logger.info(
            "Payment approved",
            extra={
                "payment_id": saved_payment.id,
                "order_id": order.id,
                "verified_by_telegram_id": actor.telegram_id,
            },
        )
        return PaymentDecisionResult(
            payment=PaymentRead.model_validate(saved_payment),
            order_state=order.state,
            customer_telegram_id=customer_tg_id,
        )

    async def reject_payment(
        self,
        actor: AuthContext,
        payment_id: int,
        *,
        reason: str | None = None,
    ) -> PaymentDecisionResult:
        """Reject a pending payment transactionally and return order to awaiting_payment."""
        AuthService.authorize(actor, Permission.VERIFY_PAYMENTS)

        payment = await self._payments.get_by_id(payment_id, for_update=True)
        if payment is None:
            raise NotFoundError(f"Payment {payment_id} not found.")
        if payment.status != PaymentStatus.PENDING:
            raise ConflictError(
                f"Payment #{payment.id} has already been processed ({payment.status.value})."
            )

        order = await self._orders.get_by_id(payment.order_id, for_update=True)
        if order is None:
            raise NotFoundError(f"Order {payment.order_id} not found.")
        if order.state != OrderState.PAYMENT_SUBMITTED:
            raise InvalidStateTransitionError(
                f"Order #{order.id} is in state '{order.state.value}', "
                "expected 'payment_submitted'."
            )

        payment.status = PaymentStatus.REJECTED
        payment.verified_by = actor.user_id
        payment.verified_at = datetime.now(UTC)
        payment.rejection_reason = (reason or "").strip() or None
        # Return order to awaiting_payment so customer can submit another attempt.
        order.state = OrderState.AWAITING_PAYMENT

        saved_payment = await self._payments.save(payment)
        await self._orders.save(order)

        customer_tg_id = saved_payment.order.user.telegram_id if saved_payment.order.user else None
        logger.info(
            "Payment rejected",
            extra={
                "payment_id": saved_payment.id,
                "order_id": order.id,
                "verified_by_telegram_id": actor.telegram_id,
            },
        )
        return PaymentDecisionResult(
            payment=PaymentRead.model_validate(saved_payment),
            order_state=order.state,
            customer_telegram_id=customer_tg_id,
        )
