from decimal import Decimal

import pytest

from app.core.exceptions import ValidationError
from app.models.catalog import CategoryArgsKeys
from app.models.enums import CategoryArgDataType
from app.services.attribute_validator import (
    coerce_and_normalize_value,
    normalize_allowed_values,
    validate_attribute_value,
    validate_product_attributes,
)


def _make_key(
    arg_id: int,
    name: str,
    data_type: CategoryArgDataType,
    *,
    is_required: bool = False,
    allowed_values: list[object] | None = None,
) -> CategoryArgsKeys:
    return CategoryArgsKeys(
        id=arg_id,
        category_id=1,
        arg_name=name,
        data_type=data_type,
        is_required=is_required,
        allowed_values=allowed_values,
    )


def test_coerce_all_data_types() -> None:
    assert coerce_and_normalize_value(CategoryArgDataType.STRING, "  Sony  ", "brand") == "Sony"
    assert coerce_and_normalize_value(CategoryArgDataType.INTEGER, "42", "battery") == "42"
    assert coerce_and_normalize_value(CategoryArgDataType.DECIMAL, Decimal("2.50"), "w") == "2.5"
    assert coerce_and_normalize_value(CategoryArgDataType.DECIMAL, "100.00", "w") == "100"
    assert coerce_and_normalize_value(CategoryArgDataType.BOOLEAN, True, "anc") == "true"
    assert coerce_and_normalize_value(CategoryArgDataType.BOOLEAN, "no", "anc") == "false"


def test_coerce_rejects_invalid_values() -> None:
    with pytest.raises(ValidationError):
        coerce_and_normalize_value(CategoryArgDataType.INTEGER, True, "count")
    with pytest.raises(ValidationError):
        coerce_and_normalize_value(CategoryArgDataType.INTEGER, "3.5", "count")
    with pytest.raises(ValidationError):
        coerce_and_normalize_value(CategoryArgDataType.DECIMAL, "NaN", "weight")
    with pytest.raises(ValidationError):
        coerce_and_normalize_value(CategoryArgDataType.BOOLEAN, "maybe", "anc")
    with pytest.raises(ValidationError):
        coerce_and_normalize_value(CategoryArgDataType.STRING, "   ", "brand")


def test_allowed_values_and_required_checks() -> None:
    color = _make_key(
        1,
        "color",
        CategoryArgDataType.STRING,
        is_required=True,
        allowed_values=["black", "white"],
    )
    anc = _make_key(2, "noise_cancellation", CategoryArgDataType.BOOLEAN)

    assert normalize_allowed_values(CategoryArgDataType.STRING, ["a", "a", "b"], "x") == ["a", "b"]
    assert validate_attribute_value(color, "black") == "black"

    with pytest.raises(ValidationError, match="Allowed values"):
        validate_attribute_value(color, "red")

    # Missing required attribute rejected
    with pytest.raises(ValidationError, match="Missing required"):
        validate_product_attributes(
            category_keys=[color, anc], provided={"noise_cancellation": True}
        )

    # Foreign / unknown attribute rejected
    with pytest.raises(ValidationError, match="does not belong"):
        validate_product_attributes(
            category_keys=[color, anc],
            provided={"color": "black", "screen_size": "6.5"},
        )

    validated = validate_product_attributes(
        category_keys=[color, anc],
        provided={"color": "white", "noise_cancellation": "yes"},
    )
    assert validated == {1: "white", 2: "true"}
