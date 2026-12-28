from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.exceptions import ValidationError
from app.models.catalog import CategoryArgsKeys
from app.models.enums import CategoryArgDataType

_TRUE_VALUES = frozenset({"true", "1", "yes", "y", "on"})
_FALSE_VALUES = frozenset({"false", "0", "no", "n", "off"})


def _format_decimal(value: Decimal) -> str:
    """Format Decimal without scientific notation or redundant fractional zeros."""
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def coerce_and_normalize_value(data_type: CategoryArgDataType, raw_value: Any, name: str) -> str:
    """Validate ``raw_value`` against ``data_type`` and return its canonical string form."""
    if raw_value is None:
        raise ValidationError(f"Attribute '{name}' cannot be empty.")

    if data_type == CategoryArgDataType.STRING:
        if isinstance(raw_value, (bool, list, dict)):
            raise ValidationError(f"Attribute '{name}' must be a string.")
        cleaned = str(raw_value).strip()
        if not cleaned:
            raise ValidationError(f"Attribute '{name}' cannot be empty.")
        return cleaned

    if data_type == CategoryArgDataType.INTEGER:
        if isinstance(raw_value, bool):
            raise ValidationError(f"Attribute '{name}' must be an integer, not a boolean.")
        if isinstance(raw_value, int):
            return str(raw_value)
        if isinstance(raw_value, str):
            text = raw_value.strip()
            try:
                if "." in text or "e" in text.lower():
                    raise ValueError
                return str(int(text))
            except ValueError as exc:
                raise ValidationError(f"Attribute '{name}' must be an integer.") from exc
        raise ValidationError(f"Attribute '{name}' must be an integer.")

    if data_type == CategoryArgDataType.DECIMAL:
        if isinstance(raw_value, bool):
            raise ValidationError(f"Attribute '{name}' must be a decimal number, not a boolean.")
        if isinstance(raw_value, (Decimal, int, float, str)):
            text = str(raw_value).strip()
            try:
                dec = Decimal(text)
            except InvalidOperation as exc:
                raise ValidationError(
                    f"Attribute '{name}' must be a valid decimal number."
                ) from exc
            if not dec.is_finite():
                raise ValidationError(f"Attribute '{name}' must be a finite number.")
            return _format_decimal(dec)
        raise ValidationError(f"Attribute '{name}' must be a valid decimal number.")

    if data_type == CategoryArgDataType.BOOLEAN:
        if isinstance(raw_value, bool):
            return "true" if raw_value else "false"
        if isinstance(raw_value, str):
            lowered = raw_value.strip().lower()
            if lowered in _TRUE_VALUES:
                return "true"
            if lowered in _FALSE_VALUES:
                return "false"
        raise ValidationError(f"Attribute '{name}' must be a boolean (true/false).")

    raise ValidationError(f"Unsupported attribute data type: {data_type}.")


def normalize_allowed_values(
    data_type: CategoryArgDataType,
    allowed_values: list[Any] | None,
    name: str,
) -> list[str] | None:
    """Validate every allowed value against the attribute's data type."""
    if allowed_values is None:
        return None
    if len(allowed_values) == 0:
        raise ValidationError(f"allowed_values for '{name}' cannot be empty.")

    normalized: list[str] = []
    seen: set[str] = set()
    for item in allowed_values:
        val = coerce_and_normalize_value(data_type, item, name)
        if val not in seen:
            normalized.append(val)
            seen.add(val)
    return normalized


def validate_attribute_value(arg_key: CategoryArgsKeys, raw_value: Any) -> str:
    """Validate a single product attribute value against its ``CategoryArgsKeys`` definition."""
    normalized = coerce_and_normalize_value(arg_key.data_type, raw_value, arg_key.arg_name)

    if arg_key.allowed_values is not None:
        allowed_normalized = [
            coerce_and_normalize_value(arg_key.data_type, option, arg_key.arg_name)
            for option in arg_key.allowed_values
        ]
        if normalized not in allowed_normalized:
            allowed_str = ", ".join(allowed_normalized)
            raise ValidationError(
                f"Invalid value '{raw_value}' for attribute '{arg_key.arg_name}'. "
                f"Allowed values: {allowed_str}."
            )

    return normalized


def validate_product_attributes(
    *,
    category_keys: Sequence[CategoryArgsKeys],
    provided: dict[str, Any],
    existing_arg_ids: Iterable[int] = (),
    enforce_required: bool = True,
) -> dict[int, str]:
    """Validate dynamic attributes for a product.

    Ensures:
    1. Every provided attribute belongs to the product's category.
    2. Every value matches its data type and optional ``allowed_values``.
    3. All required category attributes are present (when ``enforce_required=True``).

    Returns a mapping of ``{arg_id: normalized_value}``.
    """
    keys_by_name = {key.arg_name.lower(): key for key in category_keys}
    validated: dict[int, str] = {}

    for raw_name, raw_value in provided.items():
        key_name = raw_name.strip().lower().replace(" ", "_")
        arg_key = keys_by_name.get(key_name)
        if arg_key is None:
            raise ValidationError(
                f"Attribute '{raw_name}' does not belong to this product's category."
            )
        validated[arg_key.id] = validate_attribute_value(arg_key, raw_value)

    if enforce_required:
        present_ids = set(existing_arg_ids) | set(validated.keys())
        missing = [
            key.arg_name for key in category_keys if key.is_required and key.id not in present_ids
        ]
        if missing:
            missing_str = ", ".join(sorted(missing))
            raise ValidationError(f"Missing required attribute(s): {missing_str}.")

    return validated
