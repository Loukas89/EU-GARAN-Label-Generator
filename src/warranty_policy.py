
"""Company-specific GARAN warranty duration policy.

The fictional company accepts only whole-number durations
of at least three years.
"""

from decimal import Decimal, InvalidOperation
from numbers import Integral, Real
import math
import re


class WarrantyYearsError(ValueError):
    """Invalid company GARAN warranty duration."""


def validate_integer_warranty_years(value) -> str:
    """
    Validate and normalize warranty duration.

    Accepted:
        3
        "3"
        5
        "10"
        5.0 (numeric Excel value representing 5)

    Rejected:
        2
        4.5
        "4,5"
        "5.5"
        "5.0"
        empty values
        booleans

    Returns a normalized string containing
    only the integer number of years.
    """

    error_message = (
        "GARAN warranty must be a whole number "
        "of years greater than 2."
    )

    if value is None or isinstance(value, bool):
        raise WarrantyYearsError(error_message)

    if isinstance(value, str):
        cleaned = value.strip()

        # Textual values must contain digits only.
        if not re.fullmatch(r"[0-9]+", cleaned):
            raise WarrantyYearsError(error_message)

        years = int(cleaned)

    elif isinstance(value, Integral):
        years = int(value)

    elif isinstance(value, (Real, Decimal)):
        if isinstance(value, Real):
            if not math.isfinite(value):
                raise WarrantyYearsError(error_message)

        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise WarrantyYearsError(error_message)

        if not decimal_value.is_finite():
            raise WarrantyYearsError(error_message)

        if decimal_value != decimal_value.to_integral_value():
            raise WarrantyYearsError(error_message)

        years = int(decimal_value)

    else:
        raise WarrantyYearsError(error_message)

    if years <= 2:
        raise WarrantyYearsError(error_message)

    return str(years)
