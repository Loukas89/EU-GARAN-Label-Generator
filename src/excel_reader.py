
from dataclasses import dataclass, field
from hashlib import sha256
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

# Match only the unedited demo shipped in dataset/, never a user's edited copy.
DEMO_SHA256 = "7c2d6c0f3d55fecbee78d499e0e8a8d7451b9b3e7ded2aa9ae30562eb3b400d5"
HEADER_ROWS = 30

COMPACT_COLUMNS = frozenset({"Code", "Brand", "Warranty Years"})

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
    compact: bool = False
    sheet_name: str = ""
    header_row: int = 0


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

def find_workbook(directory: Path) -> Path:
    """Choose one input without guessing between different catalogues."""
    try:
        paths = sorted(
            path for path in directory.iterdir()
            if path.suffix.casefold() == ".xlsx" and not path.name.startswith("~$")
            and path.is_file()
        )
        demo = directory / DEFAULT_EXCEL_PATH.name
        if len(paths) > 1 and demo in paths and demo.stat().st_size == 3924:
            if sha256(demo.read_bytes()).hexdigest() == DEMO_SHA256:
                paths.remove(demo)
    except OSError as exc:
        raise ExcelReaderError(f"Cannot inspect {directory}: {exc}") from exc
    if not paths:
        raise ExcelReaderError(f"No .xlsx file in {directory}. Specify --input PATH.")
    if len(paths) > 1:
        names = ", ".join(path.name for path in paths)
        raise ExcelReaderError(f"Multiple workbooks: {names}. Specify --input PATH.")
    return paths[0]


HEADINGS = {name.casefold(): name for name in REQUIRED_COLUMNS}
HEADINGS["sku"] = "Code"


def locate_header(worksheet):
    """Match known fields only. An incomplete full layout must never become compact."""
    rows = worksheet.iter_rows(max_row=HEADER_ROWS, values_only=True)
    for number, row in enumerate(rows, 1):
        mapping = {}
        duplicates = set()
        for index, value in enumerate(row):
            key = " ".join(cell_to_text(value).split()).casefold()
            name = HEADINGS.get(key)
            if name:
                if name in mapping:
                    duplicates.add(name)
                mapping[name] = index
        if not COMPACT_COLUMNS.issubset(mapping):
            continue
        if duplicates:
            raise ExcelReaderError("Duplicate column heading: " + ", ".join(sorted(duplicates)))
        if mapping.keys() != COMPACT_COLUMNS:
            missing = [key for key in REQUIRED_COLUMNS if key not in mapping]
            if missing:
                raise ExcelReaderError("Missing required Excel columns: " + ", ".join(missing))
        return number, mapping
    return None


def select_sheet(workbook, sheet_name):
    sheets = [ws for ws in workbook.worksheets if ws.sheet_state == "visible"]
    if sheet_name is not None:
        sheets = [ws for ws in sheets if ws.title == sheet_name]
        if not sheets:
            raise ExcelReaderError(f"Visible worksheet not found: {sheet_name!r}")
    candidates = []
    for ws in sheets:
        try:
            header = locate_header(ws)
        except ExcelReaderError as exc:
            raise ExcelReaderError(f"{ws.title}: {exc}. Use --sheet NAME to select a sheet.") from exc
        if header:
            candidates.append((ws, *header))
    if not candidates:
        raise ExcelReaderError(
            f"No visible worksheet with Code, Brand and Warranty Years in the first {HEADER_ROWS} rows."
        )
    if len(candidates) > 1:
        names = ", ".join(ws.title for ws, _, _ in candidates)
        raise ExcelReaderError(f"Multiple product sheets: {names}. Specify --sheet NAME.")
    return candidates[0]


# ==================================================
# PRODUCT READING
# ==================================================

def read_products(
    excel_path: Path | None = None, *, sheet_name: str | None = None,
) -> ExcelReadResult:
    """
    Read and validate GARAN product records.

    Duplicate Code detection is performed before
    product validation, including invalid rows.
    """

    if excel_path is None:
        excel_path = find_workbook(DEFAULT_EXCEL_PATH.parent)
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
        worksheet, header_row, mapping = select_sheet(workbook, sheet_name)
        result.sheet_name = worksheet.title
        result.header_row = header_row
        result.compact = mapping.keys() == COMPACT_COLUMNS

        for row_number, row in enumerate(
            worksheet.iter_rows(min_row=header_row + 1, values_only=True),
            start=header_row + 1,
        ):
            # Ignore notes or totals that only occupy unrelated columns.
            if not any(i < len(row) and cell_to_text(row[i]) for i in mapping.values()):
                continue

            result.total_rows += 1

            def get_value(column_name):
                index = mapping[column_name]

                if index >= len(row):
                    return None

                return row[index]

            code = cell_to_text(get_value("Code"))
            model = code if result.compact else cell_to_text(get_value("Model Identifier"))

            def confirmation(column):
                if result.compact:
                    return None
                return parse_boolean(get_value(column), column)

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
                    brand=cell_to_text(get_value("Brand")),
                    model_identifier=model,
                    warranty_years=cell_to_text(get_value("Warranty Years")),
                    producer_guarantee_confirmed=confirmation("Producer Guarantee Confirmed"),
                    entire_product_covered=confirmation("Entire Product Covered"),
                    no_additional_cost=confirmation("No Additional Cost"),
                    compact_input=result.compact,
                )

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
                        "model": model,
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
