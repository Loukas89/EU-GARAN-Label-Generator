
import argparse
import os
import shutil
import sys
import tempfile

from pathlib import Path

from excel_reader import (
    DEFAULT_EXCEL_PATH,
    find_workbook,
    ExcelReaderError,
    read_products,
)
from exporter import OUTPUT_DIRECTORIES
from label_generator import generate_product_labels
from layout_validator import validate_label_layout, validation_page
from cmyk import export_cmyk
from print_checks import render_label, verify_qr, export_print_proof
from year_alignment import align_staged_years, verify_gap
from report_generator import (
    GenerationReport,
    ReportGenerationError,
    save_generation_report,
)
from font_validator import (
    FontValidationError,
    validate_inter_installation,
)


# ==================================================
# PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"

SVG_VARIANTS = (
    "colour",
    "black_white",
    "nested",
)


# ==================================================
# COMMAND LINE
# ==================================================

def parse_arguments():
    """Read command-line arguments."""

    parser = argparse.ArgumentParser(
        description="EU GARAN SVG Label Generator"
    )

    parser.add_argument(
        "--input",
        type=Path,
        help="Workbook path. By default, discover a single .xlsx in dataset/.",
    )
    parser.add_argument(
        "--sheet", help="Name of the visible worksheet to read if several match.",
    )

    parser.add_argument("--print-pdf", action="store_true",
                        help="Also generate a 95 x 100 mm monochrome K-only CMYK PDF using Inkscape.")
    parser.add_argument("--template-position", action="store_true",
                        help="Keep the original XX position instead of aligning to the calendar.")
    return parser.parse_args()


# ==================================================
# SAFE SVG PUBLICATION
# ==================================================

def publish_validated_files(
    generated_files: dict,
    backup_dir: Path,
) -> dict:
    """
    Publish validated SVG files.

    Prepare temporary copies in their destination
    directories to allow atomic individual replacement.

    Restore existing files when publication fails.
    """

    variants = SVG_VARIANTS + (("cmyk",) if "cmyk" in generated_files else ())
    if set(generated_files) != set(variants):
        raise ValueError(
            "Generated SVG variants are incomplete."
        )

    backup_dir = Path(backup_dir)
    backup_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    destinations = {}
    prepared_files = {}
    backups = {}
    published = []

    try:
        # ------------------------------------------
        # 1. Verify and prepare all SVG files
        # ------------------------------------------

        for variant in variants:
            source = Path(generated_files[variant])

            if not source.is_file():
                raise FileNotFoundError(
                    f"Missing staged SVG: {source}"
                )

            destination_dir = OUTPUT_DIRECTORIES["black_white" if variant == "cmyk" else variant]
            destination_dir.mkdir(
                parents=True,
                exist_ok=True,
            )

            destination = destination_dir / source.name

            destinations[variant] = destination

            # Create a temporary file on the same
            # filesystem as the final destination.
            with tempfile.NamedTemporaryFile(
                prefix=".garan_publish_",
                suffix=source.suffix,
                dir=destination_dir,
                delete=False,
            ) as temporary_file:
                prepared = Path(temporary_file.name)

            prepared_files[variant] = prepared
            shutil.copy2(source, prepared)

            # Back up any existing version.
            if destination.exists():
                backup = (
                    backup_dir
                    / f"{variant}_{destination.name}"
                )

                shutil.copy2(destination, backup)
                backups[variant] = backup

        # ------------------------------------------
        # 2. Publish the prepared SVG files
        # ------------------------------------------

        for variant in variants:
            destination = destinations[variant]

            os.replace(
                prepared_files[variant],
                destination,
            )

            published.append(variant)

    except Exception as original_error:

        # ------------------------------------------
        # 3. Attempt rollback on publication error
        # ------------------------------------------

        rollback_errors = []

        for variant in reversed(published):
            destination = destinations[variant]

            try:
                if variant in backups:
                    os.replace(
                        backups[variant],
                        destination,
                    )
                else:
                    destination.unlink(
                        missing_ok=True
                    )

            except OSError as rollback_error:
                rollback_errors.append(
                    f"{variant}: {rollback_error}"
                )

        if rollback_errors:
            raise RuntimeError(
                "SVG publication failed and rollback "
                "was incomplete. Manual inspection "
                "of output files is required. "
                + "; ".join(rollback_errors)
            ) from original_error

        raise

    finally:
        # Delete any remaining temporary copies.
        for temporary_file in prepared_files.values():
            temporary_file.unlink(
                missing_ok=True
            )

    return destinations


# ==================================================
# PRODUCT PROCESSING
# ==================================================

def prepare_label(path, variant, page, aligned):
    """The first pass uses the unchanged template anchors and checks bounds."""
    validate_label_layout(path, variant, page=page)
    if variant == "nested" and not aligned:
        return
    image = render_label(page, variant)
    if aligned:
        year_x = align_staged_years(path, variant, image)
        validate_label_layout(path, variant, page=page, year_x=year_x)
        image = render_label(page, variant)
        verify_gap(image, variant)
    if variant != "nested":
        verify_qr(image)


def process_product(product, report, page, print_pdf=False, aligned=True):
    """
    Generate, validate and publish one product.

    Automated validation does not constitute
    final EU GARAN compliance approval.
    """

    try:
        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        with tempfile.TemporaryDirectory(
            prefix="garan_staging_",
            dir=OUTPUT_DIR,
        ) as staging_directory:

            staging_path = Path(staging_directory)

            svg_directory = staging_path / "svgs"
            backup_directory = staging_path / "backups"

            svg_directory.mkdir()
            backup_directory.mkdir()

            # --------------------------------------
            # 1. Generate temporary SVG files
            # --------------------------------------

            generated_files = generate_product_labels(
                product=product,
                destination_directory=svg_directory,
            )

            if set(generated_files) != set(SVG_VARIANTS):
                raise ValueError(
                    "Not all GARAN variants were generated."
                )

            # --------------------------------------
            # 2. Validate SVG layout and typography
            # --------------------------------------

            page._garan_face_warning = False
            for variant in SVG_VARIANTS:
                prepare_label(generated_files[variant], variant, page, aligned)

            if print_pdf:
                proof = export_print_proof(
                    generated_files["black_white"], aligned=aligned
                )
                generated_files["cmyk"] = export_cmyk(proof, aligned=aligned)

            # --------------------------------------
            # 3. Publish validated SVG files
            # --------------------------------------

            final_files = publish_validated_files(
                generated_files=generated_files,
                backup_dir=backup_directory,
            )

        # ------------------------------------------
        # 4. Register technical success
        # ------------------------------------------

        report.add_success(
            code=product.code,
            brand=product.brand,
            model=product.model_identifier,
            years=product.warranty_years,
            generated_files=final_files,
            face_binding=page._garan_face_warning,
        )

        if print_pdf:
            print(f"[CMYK] {final_files['cmyk']}")
        print(f"[VALIDATED] {product.code}")

        return True

    except Exception as exc:
        # Record product failure and continue
        # processing the remaining products.

        report.add_error(
            code=product.code,
            brand=product.brand,
            model=product.model_identifier,
            years=product.warranty_years,
            message=f"{type(exc).__name__}: {exc}",
        )

        print(
            f"[FAILED] {product.code}: "
            f"{type(exc).__name__}: {exc}"
        )

        return False


# ==================================================
# EXCEL VALIDATION ERRORS
# ==================================================

def register_excel_errors(read_result, report):
    """Register rejected rows from the Excel dataset."""

    for error in read_result.errors:
        report.add_error(
            code=error.get("code", ""),
            brand=error.get("brand", ""),
            model=error.get("model", ""),
            years=error.get("years", ""),
            message=error.get(
                "error",
                "Unknown validation error.",
            ),
            row=error.get("row"),
        )

        print(
            f"[INVALID ROW {error.get('row')}] "
            f"{error.get('code', '')}: "
            f"{error.get('error', '')}"
        )


# ==================================================
# EXECUTION SUMMARY
# ==================================================

def print_summary(report, report_files):
    """Print the final batch-generation summary."""

    summary = report.summary()

    print("\n" + "=" * 55)
    print("GARAN GENERATION SUMMARY")
    print("=" * 55)

    print(f"Total:      {summary['total']}")
    print(f"Validated:  {summary['successful']}")
    print(f"Failed:     {summary['failed']}")

    print("\nGenerated report:")

    for report_type, path in report_files.items():
        print(
            f"{report_type.upper()}: {path}"
        )

    print(
        "\nIMPORTANT: VALIDATED means that the "
        "implemented automated checks passed."
    )

    print(
        "It does not constitute final EU compliance "
        "or print-production approval."
    )

    print("=" * 55)


# ==================================================
# MAIN APPLICATION
# ==================================================

def main():
    """Run the complete GARAN generation process."""

    arguments = parse_arguments()

    report = GenerationReport()

    print("=" * 55)
    print("EU GARAN SVG LABEL GENERATOR")
    print("=" * 55)

    # ----------------------------------------------
    # 1. Verify required Inter fonts
    # ----------------------------------------------

    try:
        validate_inter_installation()

    except FontValidationError as exc:
        print(f"[FONT ERROR] {exc}")
        return 1

    # ----------------------------------------------
    # 2. Read product dataset
    # ----------------------------------------------

    try:
        source = arguments.input or find_workbook(DEFAULT_EXCEL_PATH.parent)
        read_result = read_products(source, sheet_name=arguments.sheet)
        print(f"[INPUT] {source} | {read_result.sheet_name} | header row {read_result.header_row}")

    except ExcelReaderError as exc:
        print(f"[EXCEL ERROR] {exc}")
        return 1

    if read_result.compact:
        print("[NOTICE] Code is the model identifier. Eligibility must be checked separately.")

    print(
        f"\nProduct rows: {read_result.total_rows}"
    )

    print(
        f"Valid rows: {len(read_result.products)}"
    )

    print(
        f"Rejected rows: {len(read_result.errors)}"
    )

    # ----------------------------------------------
    # 3. Register invalid dataset rows
    # ----------------------------------------------

    register_excel_errors(
        read_result,
        report,
    )

    # ----------------------------------------------
    # 4. Process valid products
    # ----------------------------------------------

    if read_result.products:
        with validation_page() as page:
            for product in read_result.products:
                process_product(product, report, page, arguments.print_pdf,
                                aligned=not arguments.template_position)

    # ----------------------------------------------
    # 5. Generate execution reports
    # ----------------------------------------------

    try:
        report_files = save_generation_report(
            report
        )

    except ReportGenerationError as exc:
        print(f"[REPORT ERROR] {exc}")
        return 1

    # ----------------------------------------------
    # 6. Display final summary
    # ----------------------------------------------

    print_summary(
        report,
        report_files,
    )

    summary = report.summary()

    if summary["total"] == 0:
        return 1

    if summary["failed"] > 0:
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
