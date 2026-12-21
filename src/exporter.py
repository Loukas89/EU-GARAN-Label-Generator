
from pathlib import Path
from lxml import etree
import os
import tempfile


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"

SVG_NS = "http://www.w3.org/2000/svg"

SVG_SUFFIX = {"colour": "WEB", "black_white": "PRINT", "nested": "NESTED"}

OUTPUT_DIRECTORIES = {
    "colour": OUTPUT_DIR / "web",
    "black_white": OUTPUT_DIR / "print",
    "nested": OUTPUT_DIR / "web_nested",
}


class ExportError(Exception):
    """Raised when an SVG cannot be exported."""


def validate_svg_tree(tree, expected_viewbox=None):
    """Check the SVG root and expected document geometry."""

    root = tree.getroot()

    if root.tag != f"{{{SVG_NS}}}svg":
        raise ExportError(
            "Document root is not a valid SVG element."
        )

    viewbox = root.get("viewBox")

    if not viewbox:
        raise ExportError(
            "SVG viewBox is missing."
        )

    try:
        values = [
            float(value)
            for value in viewbox.replace(",", " ").split()
        ]
    except ValueError as exc:
        raise ExportError(
            "Invalid SVG viewBox."
        ) from exc

    if len(values) != 4:
        raise ExportError(
            "SVG viewBox requires four numbers."
        )

    if values[2] <= 0 or values[3] <= 0:
        raise ExportError(
            "SVG width and height must be positive."
        )

    if expected_viewbox is not None:
        if viewbox != expected_viewbox:
            raise ExportError(
                "SVG viewBox differs from the official template."
            )


def validate_svg_file(svg_path: Path, expected_viewbox=None):
    """Parse and validate an existing SVG file."""

    svg_path = Path(svg_path)

    if not svg_path.is_file():
        raise ExportError(
            f"SVG file not found: {svg_path}"
        )

    parser = etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        remove_blank_text=False,
    )

    try:
        tree = etree.parse(str(svg_path), parser)
    except (OSError, etree.XMLSyntaxError) as exc:
        raise ExportError(
            f"Cannot read SVG: {svg_path.name}"
        ) from exc

    validate_svg_tree(tree, expected_viewbox)

    return tree



def export_svg(
    tree,
    code: str,
    variant: str,
    expected_viewbox=None,
    destination_directory: Path | None = None,
) -> Path:
    """
    Export a validated SVG atomically.

    Supports both normal output directories and
    temporary staging directories.
    """

    if variant not in OUTPUT_DIRECTORIES:
        raise ExportError(
            f"Unsupported SVG variant: {variant}"
        )

    validate_svg_tree(tree, expected_viewbox)

    output_directory = (
        Path(destination_directory)
        if destination_directory is not None
        else OUTPUT_DIRECTORIES[variant]
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination = output_directory / (
        f"{code}_GARAN_{SVG_SUFFIX[variant]}.svg"
    )

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".svg",
            prefix=".garan_",
            dir=output_directory,
            delete=False,
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

            tree.write(
                temporary_file,
                encoding="UTF-8",
                xml_declaration=True,
            )

        validate_svg_file(
            temporary_path,
            expected_viewbox,
        )

        os.replace(
            temporary_path,
            destination,
        )

    except (OSError, etree.LxmlError) as exc:
        raise ExportError(
            f"SVG export failed for {code}: {exc}"
        ) from exc

    finally:
        if temporary_path is not None:
            temporary_path.unlink(
                missing_ok=True
            )

    return destination

