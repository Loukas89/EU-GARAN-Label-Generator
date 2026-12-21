
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from validator import (
    Product,
    ProductValidationError,
    validate_product,
)


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_EXCEL_PATH = (
    BASE_DIR / "dataset" / "products.xlsx"
)

SHEET_NAME = "Products"

REQUIRED_COLUMNS = (
    "Code",
    "Brand",
    "Model Identifier",
    "Warranty Years",
    "Producer Guarantee Confirmed",
    "Entire Product Covered",
    "No Additional Cost",
)


# ==================================================
# EXCEPTIONS AND RESULTS
# ==================================================

class ExcelReaderError(Exception):
    """Raised when the Excel file cannot be read."""


@dataclass
class ExcelReadResult:
    products: list[Product] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    total_rows: int = 0


# ==================================================
# CELL CONVERSION
# ==================================================

def cell_to_text(value) -> str:
    """Convert an Excel value to trimmed text."""

    if value is None:
        return ""

    return str(value).strip()


def parse_boolean(value, column_name: str) -> bool:
    """
    Accept explicit boolean values only.

    False is a valid parsed value, but the product
    validator will reject it for required guarantees.
    """

    if isinstance(value, bool):
        return value

    if isinstance(value, int) and value in (0, 1):
        return bool(value)

    text = cell_to_text(value).casefold()

    true_values = {
        "true", "yes", "y", "1", "ναι"
    }

    false_values = {
        "false", "no", "n", "0", "όχι", "οχι"
    }

    if text in true_values:
        return True

    if text in false_values:
        return False

    raise ValueError(
        f"Invalid boolean in '{column_name}': {value!r}. "
        "Use YES or NO."
    )


# ==================================================
# HEADER VALIDATION
# ==================================================

def get_column_mapping(worksheet) -> dict:
    """Locate required columns by exact header names."""

    header_values = next(
        worksheet.iter_rows(
            min_row=1,
            max_row=1,
            values_only=True,
        ),
        None,
    )

    if header_values is None:
        raise ExcelReaderError(
            "The Products worksheet is empty."
        )

    mapping = {}

    for index, value in enumerate(header_values):
        heading = cell_to_text(value)

        if heading == "SKU":  # Compatibility with older workbooks only
            heading = "Code"
        if heading:
            if heading in mapping:
                raise ExcelReaderError(
                    f"Duplicate column heading: {heading}"
                )

            mapping[heading] = index

    missing = [
        column
        for column in REQUIRED_COLUMNS
        if column not in mapping
    ]

    if missing:
        raise ExcelReaderError(
            "Missing required Excel columns: "
            + ", ".join(missing)
        )

    return mapping


# ==================================================
# PRODUCT READING
# ==================================================

def read_products(
    excel_path: Path = DEFAULT_EXCEL_PATH,
) -> ExcelReadResult:
    """
    Read and validate GARAN product records.

    Duplicate Code detection is performed before
    product validation, including invalid rows.
    """

    excel_path = Path(excel_path).resolve()

    if not excel_path.is_file():
        raise ExcelReaderError(
            f"Excel file not found: {excel_path}"
        )

    result = ExcelReadResult()
    seen_codes = {}

    try:
        workbook = load_workbook(
            filename=excel_path,
            read_only=True,
            data_only=True,
        )

    except Exception as exc:
        raise ExcelReaderError(
            f"Could not open Excel file: {exc}"
        ) from exc

    try:
        if SHEET_NAME not in workbook.sheetnames:
            raise ExcelReaderError(
                f"Required worksheet '{SHEET_NAME}' "
                "was not found."
            )

        worksheet = workbook[SHEET_NAME]

        mapping = get_column_mapping(worksheet)

        for row_number, row in enumerate(
            worksheet.iter_rows(
                min_row=2,
                values_only=True,
            ),
            start=2,
        ):
            # Ignore completely empty rows.
            if not any(
                value is not None
                and cell_to_text(value) != ""
                for value in row
            ):
                continue

            result.total_rows += 1

            def get_value(column_name):
                index = mapping[column_name]

                if index >= len(row):
                    return None

                return row[index]

            code = cell_to_text(
                get_value("Code")
            )

            try:
                # ----------------------------------
                # 1. Detect duplicates
                # ----------------------------------

                if code:
                    normalized_code = code.casefold()

                    if normalized_code in seen_codes:
                        raise ValueError(
                            f"Duplicate Code '{code}'. "
                            "First occurrence at row "
                            f"{seen_codes[normalized_code]}."
                        )

                    seen_codes[normalized_code] = row_number

                # ----------------------------------
                # 2. Parse product information
                # ----------------------------------

                product = Product(
                    code=code,
                    brand=cell_to_text(
                        get_value("Brand")
                    ),
                    model_identifier=cell_to_text(
                        get_value("Model Identifier")
                    ),
                    warranty_years=cell_to_text(
                        get_value("Warranty Years")
                    ),
                    producer_guarantee_confirmed=parse_boolean(
                        get_value(
                            "Producer Guarantee Confirmed"
                        ),
                        "Producer Guarantee Confirmed",
                    ),
                    entire_product_covered=parse_boolean(
                        get_value(
                            "Entire Product Covered"
                        ),
                        "Entire Product Covered",
                    ),
                    no_additional_cost=parse_boolean(
                        get_value("No Additional Cost"),
                        "No Additional Cost",
                    ),
                )

                # ----------------------------------
                # 3. Validate legal input conditions
                # ----------------------------------

                validated = validate_product(product)

                result.products.append(validated)

            except (
                ValueError,
                ProductValidationError,
                TypeError,
            ) as exc:

                result.errors.append(
                    {
                        "row": row_number,
                        "code": code,
                        "brand": cell_to_text(get_value("Brand")),
                        "model": cell_to_text(get_value("Model Identifier")),
                        "years": cell_to_text(get_value("Warranty Years")),
                        "error": str(exc),
                    }
                )

    except ExcelReaderError:
        raise

    except Exception as exc:
        raise ExcelReaderError(
            f"Error while reading Excel rows: {exc}"
        ) from exc

    finally:
        workbook.close()

    return result
