from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StorePaymentInfoUpdate(BaseModel):
    """Owner-only update for store bank card and payment instructions."""

    store_name: str | None = Field(default=None, min_length=1, max_length=120)
    card_number: str = Field(min_length=8, max_length=32)
    card_holder_name: str = Field(min_length=2, max_length=120)
    bank_name: str | None = Field(default=None, max_length=120)
    iban: str | None = Field(default=None, max_length=40)
    payment_instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("card_number", "card_holder_name")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("store_name", "bank_name", "iban", "payment_instructions")
    @classmethod
    def _clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class StoreSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    store_name: str = "CartPilot"
    card_number: str | None = None
    card_holder_name: str | None = None
    bank_name: str | None = None
    iban: str | None = None
    payment_instructions: str | None = None
    updated_at: datetime | None = None

    @property
    def is_payment_configured(self) -> bool:
        return bool(self.card_number and self.card_holder_name)
