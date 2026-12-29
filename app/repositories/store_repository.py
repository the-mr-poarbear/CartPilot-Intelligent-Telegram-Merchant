from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.store import StoreSettings


class StoreSettingsRepository:
    """Async SQLAlchemy repository for singleton ``store_settings``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> StoreSettings | None:
        result = await self._session.execute(select(StoreSettings).where(StoreSettings.id == 1))
        return result.scalar_one_or_none()

    async def upsert(
        self,
        *,
        store_name: str | None,
        card_number: str,
        card_holder_name: str,
        bank_name: str | None,
        iban: str | None,
        payment_instructions: str | None,
        updated_by: int,
    ) -> StoreSettings:
        settings = await self.get()
        if settings is None:
            settings = StoreSettings(
                id=1,
                store_name=store_name or "CartPilot",
                card_number=card_number,
                card_holder_name=card_holder_name,
                bank_name=bank_name,
                iban=iban,
                payment_instructions=payment_instructions,
                updated_by=updated_by,
            )
            self._session.add(settings)
        else:
            if store_name is not None:
                settings.store_name = store_name
            settings.card_number = card_number
            settings.card_holder_name = card_holder_name
            settings.bank_name = bank_name
            settings.iban = iban
            settings.payment_instructions = payment_instructions
            settings.updated_by = updated_by

        await self._session.flush()
        await self._session.refresh(settings)
        return settings
