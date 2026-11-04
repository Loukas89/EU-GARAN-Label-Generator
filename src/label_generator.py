from __future__ import annotations

from copy import deepcopy
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
import re

from lxml import etree
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from exporter import export_svg
from validator import Product, validate_product


# ==================================================
# PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
NAMESPACES = {"svg": SVG_NAMESPACE}

# Retain previous modes.
# Centering is the new default, as requested.

PLACEMENT_MODES = (
    "center",
    "official",
    "right_align_preview",
)


# ==================================================
# SVG TEMPLATES
# ==================================================

TEMPLATES = {
    "colour": {
        "filename": "GARAN Label_colour.svg",
        "viewbox": "0 0 269.29 283.46",
        "fields": {
            "Brand/Trademark": "translate(6.32 74.52)",
            "Model identifier": "translate(196.75 74.52)",
            "XX": "translate(5.07 150.57)",
        },
    },
    "black_white": {
        "filename": "GARAN Label_black and white.svg",
        "viewbox": "0 0 269.29 283.46",
        "fields": {
            "Brand/Trademark": "translate(6.05 74.87)",
            "Model identifier": "translate(196.48 74.87)",
            "XX": "translate(4.8 150.92)",
        },
    },
    "nested": {
        "filename": "GARAN Label_nested display.svg",
        "viewbox": "0 0 368.5 56.69",
        "fields": {
            "XX": "translate(10.39 46.65)",
        },
    },
}


# ==================================================
# EXCEPTION
# ==================================================

class LabelGenerationError(Exception):
    """Raised when a GARAN SVG cannot be safely generated."""


# ==================================================
# SECURE XML PARSING
# ==================================================

def create_secure_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        remove_blank_text=False,
    )


def load_template(variant: str) -> etree._ElementTree:

    if variant not in TEMPLATES:
        raise LabelGenerationError(
            f"Unsupported SVG variant: {variant}"
        )

    template_path = (
        TEMPLATE_DIR / TEMPLATES[variant]["filename"]
    )

    if not template_path.is_file():
        raise LabelGenerationError(
            f"Missing SVG template: {template_path}"
        )

    try:
        tree = etree.parse(
            str(template_path),
            parser=create_secure_parser(),
        )

    except (OSError, etree.XMLSyntaxError) as exc:
        raise LabelGenerationError(
            f"Cannot read SVG template: {exc}"
        ) from exc

    root = tree.getroot()

    if root.tag != f"{{{SVG_NAMESPACE}}}svg":
        raise LabelGenerationError(
            "Template root is not SVG."
        )

    if root.get("viewBox") != TEMPLATES[variant]["viewbox"]:
        raise LabelGenerationError(
            f"Unexpected viewBox in {variant}."
        )

    return tree


# ==================================================
# SVG TEXT UTILITIES
# ==================================================

def get_text_content(element: etree._Element) -> str:
    return "".join(element.itertext()).strip()


def locate_editable_fields(
    tree: etree._ElementTree,
    variant: str,
    expect_placeholder_text: bool = True,
) -> dict[str, etree._Element]:

    if variant not in TEMPLATES:
        raise LabelGenerationError(
            f"Unsupported variant: {variant}"
        )

    result = {}

    for field, transform in (
        TEMPLATES[variant]["fields"].items()
    ):

        matches = tree.getroot().xpath(
            ".//svg:text[@transform=$t]",
            namespaces=NAMESPACES,
            t=transform,
        )

        if len(matches) != 1:
            raise LabelGenerationError(
                f"Cannot uniquely locate {variant}/{field}."
            )

        if (
            expect_placeholder_text
            and get_text_content(matches[0]) != field
        ):
            raise LabelGenerationError(
                f"Unexpected placeholder: {variant}/{field}."
            )

        result[field] = matches[0]

    return result


def locate_modified_fields(
    tree: etree._ElementTree,
    variant: str,
):
    """Find fields before a translation is applied."""

    return locate_editable_fields(
        tree,
        variant,
        expect_placeholder_text=False,
    )


# ==================================================
# TEXT REPLACEMENT
# ==================================================

def _clear_field_text(element: etree._Element) -> None:
    """
    Erase text and descendant tails.

    Preserve SVG tags, CSS classes, font declarations
    and other attributes.
    """

    for node in element.iter():
        node.text = None

        if node is not element:
            node.tail = None


def replace_field(
    element: etree._Element,
    replacement: str,
) -> None:

    if (
        not isinstance(replacement, str)
        or not replacement.strip()
    ):
        raise LabelGenerationError(
            "Replacement must be nonempty text."
        )

    _clear_field_text(element)

    spans = element.xpath(
        ".//svg:tspan",
        namespaces=NAMESPACES,
    )

    if spans:
        spans[0].text = replacement
    else:
        element.text = replacement


def clear_editable_text(
    tree: etree._ElementTree,
    variant: str,
) -> None:
    """Compatibility helper for XML comparisons."""

    fields = locate_editable_fields(
        tree,
        variant,
        expect_placeholder_text=False,
    )

    for element in fields.values():
        _clear_field_text(element)


# ==================================================
# SVG TRANSFORM UTILITIES
# ==================================================

def _parse_translate(
    transform: str,
) -> tuple[float, float]:

    match = re.fullmatch(
        r"translate\(\s*([-+]?\d+(?:\.\d+)?)\s+"
        r"([-+]?\d+(?:\.\d+)?)\s*\)",
        transform,
    )

    if not match:
        raise LabelGenerationError(
            f"Unsupported XX transform: {transform}"
        )

    return (
        float(match.group(1)),
        float(match.group(2)),
    )


def _text_indices(
    tree: etree._ElementTree,
    variant: str,
) -> dict[str, int]:
    """
    Identify editable elements by their XML positions.

    These positions remain usable after XX is moved.
    """

    fields = locate_editable_fields(
        tree,
        variant,
    )

    texts = tree.getroot().xpath(
        ".//svg:text",
        namespaces=NAMESPACES,
    )

    return {
        field: next(
            i
            for i, element in enumerate(texts)
            if element is target
        )
        for field, target in fields.items()
    }


# ==================================================
# STRUCTURAL INTEGRITY
# ==================================================

def verify_integrity(
    original_tree: etree._ElementTree,
    modified_tree: etree._ElementTree,
    variant: str,
    allow_xx_transform_change: bool = False,
) -> None:
    """
    Compare complete SVG trees.

    Only editable text may change.
    Optionally allow a horizontal XX translation.

    Changes to fonts, CSS, QR, artwork and other
    SVG attributes are rejected.
    """

    old = deepcopy(original_tree)
    new = deepcopy(modified_tree)

    indices = _text_indices(
        old,
        variant,
    )

    original_texts = old.getroot().xpath(
        ".//svg:text",
        namespaces=NAMESPACES,
    )

    modified_texts = new.getroot().xpath(
        ".//svg:text",
        namespaces=NAMESPACES,
    )

    if len(original_texts) != len(modified_texts):
        raise LabelGenerationError(
            "SVG text structure changed."
        )

    for field, index in indices.items():

        original_element = original_texts[index]
        new_element = modified_texts[index]

        expected_transform = (
            TEMPLATES[variant]["fields"][field]
        )

        current_transform = new_element.get(
            "transform"
        )

        if (
            field == "XX"
            and allow_xx_transform_change
        ):

            old_y = _parse_translate(
                expected_transform
            )[1]

            new_x, new_y = _parse_translate(
                current_transform or ""
            )

            if (
                not isfinite(new_x)
                or abs(new_y - old_y) > 1e-6
            ):
                raise LabelGenerationError(
                    "XX vertical transform changed."
                )

            # Normalize XX transform in comparison copy.
            new_element.set(
                "transform",
                expected_transform,
            )

        elif current_transform != expected_transform:

            raise LabelGenerationError(
                f"Unauthorized transform change: {field}"
            )

        _clear_field_text(
            original_element
        )

        _clear_field_text(
            new_element
        )

    original_bytes = etree.tostring(
        old.getroot(),
        method="c14n",
    )

    modified_bytes = etree.tostring(
        new.getroot(),
        method="c14n",
    )

    if original_bytes != modified_bytes:
        raise LabelGenerationError(
            "Unauthorized SVG artwork, "
            "font or structure change."
        )


# ==================================================
# PRODUCT FIELD MAPPING
# ==================================================

def build_replacements(
    product: Product,
    variant: str,
) -> dict[str, str]:

    if variant not in TEMPLATES:
        raise LabelGenerationError(
            f"Unsupported variant: {variant}"
        )

    values = {
        "Brand/Trademark": product.brand,
        "Model identifier": product.model_identifier,
        "XX": product.warranty_years,
    }

    return {
        name: values[name]
        for name in TEMPLATES[variant]["fields"]
    }


# ==================================================
# CHROMIUM NUMBER MEASUREMENT
# ==================================================

MEASURE_NUMBER_SCRIPT = r"""
(index) => {

    const svg = document.querySelector("svg");

    const element = svg?.querySelectorAll("text")[index];

    if (!element) {
        throw new Error("XX text element missing.");
    }

    const bbox = element.getBBox();

    const root = svg.getScreenCTM();
    const item = element.getScreenCTM();

    if (!root || !item) {
        throw new Error("SVG matrix unavailable.");
    }

    const matrix = root
        .inverse()
        .multiply(item);

    const corners = [
        [bbox.x, bbox.y],
        [bbox.x + bbox.width, bbox.y],
        [bbox.x, bbox.y + bbox.height],
        [bbox.x + bbox.width, bbox.y + bbox.height],
    ];

    const xs = corners.map(([x, y]) =>
        matrix.a * x
        + matrix.c * y
        + matrix.e
    );

    const left = Math.min(...xs);
    const right = Math.max(...xs);

    return {
        left: left,
        right: right,
        width: right - left,
        center_x: (left + right) / 2,
    };
}
"""


def measure_number_in_page(
    page,
    svg_path: Path,
    index: int,
) -> dict:

    page.goto(
        svg_path.resolve().as_uri(),
        wait_until="load",
    )

    page.evaluate(
        "async () => { await document.fonts.ready; }"
    )

    return page.evaluate(
        MEASURE_NUMBER_SCRIPT,
        index,
    )


# ==================================================
# XX ALIGNMENT CALCULATION
# ==================================================

def _calculate_shift(
    original_tree: etree._ElementTree,
    modified_tree: etree._ElementTree,
    variant: str,
    mode: str,
) -> float:
    """
    Calculate XX horizontal movement.

    center:
        Match the center of the original XX box.

    right_align_preview:
        Match the right edge of the original XX box.
    """

    index = _text_indices(
        original_tree,
        variant,
    )["XX"]

    with TemporaryDirectory(
        prefix="garan_position_"
    ) as folder:

        original_path = (
            Path(folder) / "original.svg"
        )

        changed_path = (
            Path(folder) / "changed.svg"
        )

        original_tree.write(
            str(original_path),
            encoding="utf-8",
            xml_declaration=True,
        )

        modified_tree.write(
            str(changed_path),
            encoding="utf-8",
            xml_declaration=True,
        )

        try:
            with sync_playwright() as playwright:

                browser = playwright.chromium.launch(
                    headless=True
                )

                try:
                    page = browser.new_page()

                    reference = measure_number_in_page(
                        page,
                        original_path,
                        index,
                    )

                    changed = measure_number_in_page(
                        page,
                        changed_path,
                        index,
                    )

                finally:
                    browser.close()

        except PlaywrightError as exc:
            raise LabelGenerationError(
                "Chromium alignment measurement failed: "
                f"{exc}"
            ) from exc

    for item in (reference, changed):

        if not all(
            isfinite(item[key])
            for key in (
                "left",
                "right",
                "width",
                "center_x",
            )
        ):
            raise LabelGenerationError(
                "Invalid XX text measurements."
            )

        if item["width"] <= 0:
            raise LabelGenerationError(
                "XX text has invalid width."
            )

    key = (
        "center_x"
        if mode == "center"
        else "right"
    )

    shift = (
        reference[key]
        - changed[key]
    )

    if not isfinite(shift):
        raise LabelGenerationError(
            "Invalid XX positioning shift."
        )

    return shift


def calculate_preview_shift(
    original_tree,
    modified_tree,
    variant: str,
) -> float:
    """Previous right-alignment preview compatibility."""

    return _calculate_shift(
        original_tree,
        modified_tree,
        variant,
        "right_align_preview",
    )


def _move_xx(
    original_tree,
    modified_tree,
    variant: str,
    mode: str,
) -> None:

    shift = _calculate_shift(
        original_tree,
        modified_tree,
        variant,
        mode,
    )

    original_transform = (
        TEMPLATES[variant]["fields"]["XX"]
    )

    old_x, old_y = _parse_translate(
        original_transform
    )

    element = locate_modified_fields(
        modified_tree,
        variant,
    )["XX"]

    element.set(
        "transform",
        f"translate({old_x + shift:.6f} {old_y:g})",
    )


def apply_preview_alignment(
    original_tree,
    modified_tree,
    variant: str,
) -> None:
    """Previous right-alignment preview."""

    _move_xx(
        original_tree,
        modified_tree,
        variant,
        "right_align_preview",
    )


# ==================================================
# GENERATE ONE GARAN SVG
# ==================================================

def generate_label(
    product: Product,
    variant: str,
    destination_directory: Path | None = None,
    placement_mode: str = "center",
) -> Path:
    """
    Generate one GARAN SVG.

    center:
        Center only XX horizontally.

    official:
        Preserve original element positions.

    right_align_preview:
        Previous experimental right alignment.

    All modes preserve original font properties.
    """

    if variant not in TEMPLATES:
        raise LabelGenerationError(
            f"Unsupported variant: {variant}"
        )

    if placement_mode not in PLACEMENT_MODES:
        raise LabelGenerationError(
            f"Unsupported placement mode: {placement_mode}"
        )

    validated = validate_product(product)

    original = load_template(
        variant
    )

    modified = deepcopy(
        original
    )

    fields = locate_editable_fields(
        modified,
        variant,
    )

    replacements = build_replacements(
        validated,
        variant,
    )

    # Replace only authorized field contents.
    for field, value in replacements.items():
        replace_field(
            fields[field],
            value,
        )

    # Check that fonts and fixed elements are unchanged.
    verify_integrity(
        original,
        modified,
        variant,
    )

    # Move only the editable XX field if requested.
    if placement_mode != "official":
        _move_xx(
            original,
            modified,
            variant,
            placement_mode,
        )

    # Verify again after positioning.
    verify_integrity(
        original,
        modified,
        variant,
        allow_xx_transform_change=(
            placement_mode != "official"
        ),
    )

    return export_svg(
        tree=modified,
        sku=validated.sku,
        variant=variant,
        expected_viewbox=TEMPLATES[variant]["viewbox"],
        destination_directory=destination_directory,
    )


# ==================================================
# GENERATE ALL THREE GARAN SVG VARIANTS
# ==================================================

def generate_product_labels(
    product: Product,
    destination_directory: Path | None = None,
    placement_mode: str = "center",
) -> dict[str, Path]:

    validated = validate_product(
        product
    )

    return {
        variant: generate_label(
            validated,
            variant,
            destination_directory=destination_directory,
            placement_mode=placement_mode,
        )
        for variant in TEMPLATES
    }
