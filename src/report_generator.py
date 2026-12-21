
import csv
import json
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
    sku: str
    status: str
    message: str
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
        sku: str,
        generated_files: dict,
        row: Optional[int] = None,
        face_binding: bool = False,
    ):
        self.products.append(
            ProductReport(
                row=row,
                sku=sku,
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
        sku: str,
        message: str,
        row: Optional[int] = None,
    ):
        self.products.append(
            ProductReport(
                row=row,
                sku=sku,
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


def save_csv_report(
    report: GenerationReport,
    destination: Path,
):
    """Save product-level results as a CSV file."""

    with destination.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "Excel Row",
                "SKU",
                "Status",
                "Message",
                "Colour SVG",
                "Black White SVG",
                "Nested SVG",
                "Print proof PDF",
                "CMYK PDF",
            ],
        )

        writer.writeheader()

        for item in report.products:
            writer.writerow({
                "Excel Row": item.row,
                "SKU": item.sku,
                "Status": item.status,
                "Message": item.message,
                "Colour SVG": item.generated_files.get(
                    "colour", ""
                ),
                "Black White SVG": item.generated_files.get(
                    "black_white", ""
                ),
                "CMYK PDF": item.generated_files.get("cmyk", ""),
                "Print proof PDF": item.generated_files.get("proof", ""),
                "Nested SVG": item.generated_files.get(
                    "nested", ""
                ),
            })

    return destination


def save_json_report(
    report: GenerationReport,
    destination: Path,
):
    """Save machine-readable generation results."""

    data = {
        "started_at": report.started_at.isoformat(),
        "summary": report.summary(),
        "products": [
            {
                "row": item.row,
                "sku": item.sku,
                "status": item.status,
                "message": item.message,
                "generated_files": item.generated_files,
            }
            for item in report.products
        ],
    }

    with destination.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )

    return destination


def save_generation_report(
    report: GenerationReport,
) -> dict[str, Path]:
    """
    Save CSV and JSON reports.

    Each execution receives a unique report filename.
    """

    REPORTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = report.started_at.strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    csv_path = (
        REPORTS_DIR / f"garan_report_{timestamp}.csv"
    )

    json_path = (
        REPORTS_DIR / f"garan_report_{timestamp}.json"
    )

    try:
        save_csv_report(report, csv_path)
        save_json_report(report, json_path)

    except OSError as exc:
        raise ReportGenerationError(
            f"Unable to save generation reports: {exc}"
        ) from exc

    return {
        "csv": csv_path,
        "json": json_path,
    }
