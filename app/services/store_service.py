import logging

from app.core.permissions import Permission
from app.repositories.store_repository import StoreSettingsRepository
from app.schemas.store import StorePaymentInfoUpdate, StoreSettingsRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class StoreService:
    """Manage singleton store configuration and bank payment details."""

    def __init__(self, store_repository: StoreSettingsRepository) -> None:
        self._store = store_repository

    async def get_settings(self) -> StoreSettingsRead:
        """Return current store settings (or empty defaults if not configured yet)."""
        row = await self._store.get()
        if row is None:
            return StoreSettingsRead()
        return StoreSettingsRead.model_validate(row)

    async def update_payment_info(
        self,
        actor: AuthContext,
        payload: StorePaymentInfoUpdate,
    ) -> StoreSettingsRead:
        """Update store bank card and payment details. Owner only."""
        AuthService.authorize(actor, Permission.MANAGE_ADMINS)
        row = await self._store.upsert(
            store_name=payload.store_name,
            card_number=payload.card_number,
            card_holder_name=payload.card_holder_name,
            bank_name=payload.bank_name,
            iban=payload.iban,
            payment_instructions=payload.payment_instructions,
            updated_by=actor.user_id,
        )
        logger.info(
            "Store payment info updated",
            extra={"actor_telegram_id": actor.telegram_id},
        )
        return StoreSettingsRead.model_validate(row)
