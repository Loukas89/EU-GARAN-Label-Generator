
from tempfile import NamedTemporaryFile

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


BASE_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = BASE_DIR / "output" / "reports"


class ReportGenerationError(Exception):
    """Raised when a report cannot be created."""


@dataclass
class ProductReport:
    """Result of processing one product."""

    row: Optional[int]
    code: str
    brand: str
    model: str
    years: str
    status: str
    message: str
    date: datetime = field(default_factory=datetime.now)
    generated_files: dict = field(default_factory=dict)


@dataclass
class GenerationReport:
    """Complete results of one generation run."""

    started_at: datetime = field(
        default_factory=datetime.now
    )
    products: list[ProductReport] = field(
        default_factory=list
    )

    def add_success(
        self,
        code: str,
        brand: str,
        model: str,
        years: str,
        generated_files: dict,
        row: Optional[int] = None,
        face_binding: bool = False,
    ):
        self.products.append(
            ProductReport(
                row=row,
                code=code,
                brand=brand,
                model=model,
                years=years,
                status="SUCCESS",
                message=(
                    "Validated using local Inter ExtraBold binding. Check standalone SVG "
                    "rendering for Bold substitution before distribution."
                    if face_binding else "SVG labels generated successfully"
                ),
                generated_files={
                    key: str(value)
                    for key, value in generated_files.items()
                },
            )
        )

    def add_error(
        self,
        code: str,
        brand: str,
        model: str,
        years: str,
        message: str,
        row: Optional[int] = None,
    ):
        self.products.append(
            ProductReport(
                row=row,
                code=code,
                brand=brand,
                model=model,
                years=years,
                status="FAILED",
                message=str(message),
            )
        )

    def summary(self):
        successful = sum(
            item.status == "SUCCESS"
            for item in self.products
        )

        failed = sum(
            item.status == "FAILED"
            for item in self.products
        )

        return {
            "total": len(self.products),
            "successful": successful,
            "failed": failed,
        }


HEADERS = ("Code", "Brand", "Model", "Warranty Years", "Status", "Failure Reason", "Date")


def build_workbook(report):
    book = Workbook()
    sheet = book.active
    sheet.title = "GARAN"
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "B5"
    sheet.merge_cells("A1:G1")
    sheet["A1"] = "GARAN  |  Generation report"
    totals = report.summary()
    sheet.append(["Total", totals["total"], "Success", totals["successful"],
                  "Failed", totals["failed"]])
    sheet.append([])
    sheet.append(HEADERS)
    for col, width in enumerate((22, 24, 26, 19, 16, 62, 24), 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    for row in (1, 2, 4):
        sheet.row_dimensions[row].height = 26
        for cell in sheet[row]:
            cell.fill = PatternFill("solid", fgColor="E2EEF5" if row == 2 else "163854")
            cell.font = Font(bold=True, color="163854" if row == 2 else "FFFFFF")
            cell.alignment = Alignment(vertical="center")

    for index, item in enumerate(report.products, 5):
        failed = item.status == "FAILED"
        reason = item.message if failed else ""
        if item.row is not None and failed:
            reason = f"Row {item.row}: {reason}"
        values = (item.code, item.brand, item.model, item.years, item.status, reason, item.date)
        for col, value in enumerate(values, 1):
            cell = sheet.cell(index, col)
            if isinstance(value, str):
                # Write imported values and error messages as literal text.
                cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
                cell.data_type = "s"
            else:
                cell.value = value
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="F2F6FA")
        sheet.row_dimensions[index].height = 65 if failed else 32
        sheet.cell(index, 7).number_format = "dd/mm/yyyy hh:mm:ss"
        status = sheet.cell(index, 5)
        status.fill = PatternFill("solid", fgColor="FDE2E2" if failed else "DCFCE7")
        status.font = Font(bold=True, color="991B1B" if failed else "166534")
        if not failed and item.message.startswith("Validated using"):
            status.comment = Comment(item.message, "GARAN")

    sheet.auto_filter.ref = f"A4:G{sheet.max_row}"
    sheet.print_title_rows = "1:4"
    sheet.page_setup.orientation = "landscape"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    return book


def save_generation_report(report: GenerationReport) -> dict[str, Path]:
    timestamp = report.started_at.strftime("%Y%m%d_%H%M%S_%f")
    destination = REPORTS_DIR / f"garan_report_{timestamp}.xlsx"
    try:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=REPORTS_DIR, suffix=".xlsx", delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            build_workbook(report).save(staged)
            staged.replace(destination)
        finally:
            staged.unlink(missing_ok=True)
    except Exception as exc:
        raise ReportGenerationError(f"Cannot save Excel report: {exc}") from exc
    return {"xlsx": destination}
