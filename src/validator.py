
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import re


class ProductValidationError(ValueError):
    """Raised when product data violates GARAN requirements."""


@dataclass(frozen=True)
class Product:
    code: str
    brand: str
    model_identifier: str
    warranty_years: str
    producer_guarantee_confirmed: bool | None
    entire_product_covered: bool | None
    no_additional_cost: bool | None
    compact_input: bool = False


def validate_xml_text(value: str, field_name: str) -> str:
    """Reject empty values and characters invalid in XML."""

    if not isinstance(value, str):
        raise ProductValidationError(
            f"{field_name} must be text."
        )

    value = value.strip()

    if not value:
        raise ProductValidationError(
            f"{field_name} cannot be empty."
        )

    for character in value:
        code = ord(character)

        valid = (
            code in (0x9, 0xA, 0xD)
            or 0x20 <= code <= 0xD7FF
            or 0xE000 <= code <= 0xFFFD
            or 0x10000 <= code <= 0x10FFFF
        )

        if not valid:
            raise ProductValidationError(
                f"{field_name} contains invalid XML characters."
            )

    return value


def normalize_warranty_years(value) -> str:
    """
    Normalize GARAN warranty duration.

    Permitted:
        Full years greater than 2.
        Half-year increments greater than 2.

    Examples:
        3, 5, 10, 2.5, 4,5
    """

    if isinstance(value, bool):
        raise ProductValidationError(
            "Warranty duration must be numeric."
        )

    try:
        years = Decimal(
            str(value).strip().replace(",", ".")
        )
    except (InvalidOperation, ValueError) as exc:
        raise ProductValidationError(
            "Invalid warranty duration."
        ) from exc

    if not years.is_finite():
        raise ProductValidationError(
            "Warranty duration must be finite."
        )

    if years <= Decimal("2"):
        raise ProductValidationError(
            "GARAN requires a guarantee longer than 2 years."
        )

    if years % Decimal("0.5") != 0:
        raise ProductValidationError(
            "Only full years and half-year values are allowed."
        )

    if years == years.to_integral_value():
        return str(int(years))

    whole_years = int(years)
    return f"{whole_years},5"


def validate_product(product: Product) -> Product:
    """Validate a product against GARAN data requirements."""

    if not isinstance(product, Product):
        raise ProductValidationError(
            "Expected a Product object."
        )

    code = validate_xml_text(product.code, "Code")
    brand = validate_xml_text(product.brand, "Brand")
    model = validate_xml_text(
        product.model_identifier,
        "Model identifier",
    )

    if not re.fullmatch(r"[A-Za-z0-9._-]+", code):
        raise ProductValidationError(
            "Code contains unsupported filename characters."
        )

    if code in (".", ".."):
        raise ProductValidationError(
            "Code cannot be a directory reference."
        )

    years = normalize_warranty_years(
        product.warranty_years
    )

    if product.compact_input:
        if model != code or any(value is not None for value in (
            product.producer_guarantee_confirmed,
            product.entire_product_covered,
            product.no_additional_cost,
        )):
            raise ProductValidationError("Invalid three-column product.")
    else:
        if product.producer_guarantee_confirmed is not True:
            raise ProductValidationError("Producer guarantee must be confirmed.")
        if product.entire_product_covered is not True:
            raise ProductValidationError("Guarantee must cover the entire product.")
        if product.no_additional_cost is not True:
            raise ProductValidationError("Guarantee must have no additional cost.")

    return replace(product, code=code, brand=brand, model_identifier=model, warranty_years=years)


# ==================================================
# COMPANY WARRANTY DURATION POLICY
# ==================================================

from functools import wraps

from warranty_policy import (
    validate_integer_warranty_years,
    WarrantyYearsError,
)


_original_validate_product = validate_product


@wraps(_original_validate_product)
def validate_product(product):
    """
    Apply the company integer-years policy
    before existing product validation.

    All pre-existing validation rules remain active.
    """

    try:
        normalized_years = validate_integer_warranty_years(
            product.warranty_years
        )

    except WarrantyYearsError as exc:
        error_class = globals().get(
            "ValidationError",
            ValueError,
        )

        raise error_class(str(exc)) from exc

    # Preserve compatibility with the existing
    # Product dataclass and all other product fields.

    from dataclasses import replace

    normalized_product = replace(
        product,
        warranty_years=normalized_years,
    )

    return _original_validate_product(
        normalized_product
    )
