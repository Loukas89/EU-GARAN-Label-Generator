from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from lxml import etree
from exporter import export_svg
from validator import Product, validate_product


# ==================================================
# PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
NAMESPACES = {"svg": SVG_NAMESPACE}

# SVG TEMPLATES
# ==================================================

TEMPLATES = {
    "colour": {
        "filename": "GARAN Label_colour.svg",
        "sha256": "3414c8366823db39702d2557e614f882b530487ce589e903afdc98b7225e1ab1",
        "viewbox": "0 0 269.29 283.46",
        "fields": {
            "Brand/Trademark": "translate(6.32 74.52)",
            "Model identifier": "translate(196.75 74.52)",
            "XX": "translate(5.07 150.57)",
        },
    },
    "black_white": {
        "filename": "GARAN Label_black and white.svg",
        "sha256": "a5112043ed1f8eda7fcb8061b4cf76bf938c44ec26a10fd8e06375fe1ca9968d",
        "viewbox": "0 0 269.29 283.46",
        "fields": {
            "Brand/Trademark": "translate(6.05 74.87)",
            "Model identifier": "translate(196.48 74.87)",
            "XX": "translate(4.8 150.92)",
        },
    },
    "nested": {
        "filename": "GARAN Label_nested display.svg",
        "sha256": "1c1122b25f39333b329e4156b572b65f1f850592df0b061358b9404f43acb994",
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
        # Git for Windows can convert line endings on checkout.
        data = template_path.read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != TEMPLATES[variant]["sha256"]:
            raise LabelGenerationError(f"Unexpected template contents: {template_path.name}")
        tree = etree.parse(
            BytesIO(data),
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
# STRUCTURAL INTEGRITY

def verify_integrity(original_tree, modified_tree, variant):
    """Allow only the contents of the designated fields to differ."""
    old, new = deepcopy(original_tree), deepcopy(modified_tree)
    for tree in (old, new):
        clear_editable_text(tree, variant)
    if etree.tostring(old, method="c14n") != etree.tostring(new, method="c14n"):
        raise LabelGenerationError("Unexpected SVG artwork or position change.")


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
# GENERATE ONE GARAN SVG
# ==================================================

def generate_label(
    product: Product,
    variant: str,
    destination_directory: Path | None = None,
    placement_mode: str = "official",
) -> Path:
    """Replace text without changing any template coordinates."""
    if variant not in TEMPLATES:
        raise LabelGenerationError(
            f"Unsupported variant: {variant}"
        )

    if placement_mode != "official":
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

    return export_svg(
        tree=modified,
        code=validated.code,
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
    placement_mode: str = "official",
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
