from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import os
import re

from lxml import etree
from playwright.sync_api import Error as PlaywrightError, sync_playwright

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"
SVG_NS = "http://www.w3.org/2000/svg"
NS = {"svg": SVG_NS}

REFERENCE_TEMPLATES = {
    "colour": TEMPLATE_DIR / "GARAN Label_colour.svg",
    "black_white": TEMPLATE_DIR / "GARAN Label_black and white.svg",
    "nested": TEMPLATE_DIR / "GARAN Label_nested display.svg",
}

# Values verified against the supplied source SVGs.
# The CSS font-weight is 700, while the explicit 'wght' axis is 800.

FIELD_CONFIG = {
    "colour": {
        "Brand/Trademark": {
            "transform": "translate(6.32 74.52)",
            "region": (5, 60, 190, 82),
            "family": "Inter-Regular",
            "size": 9.0,
            "weight": 400,
            "axis_weight": 400,
            "spacing_em": 0.0,
        },
        "Model identifier": {
            "transform": "translate(196.75 74.52)",
            "region": (190, 60, 268, 82),
            "family": "Inter-Regular",
            "size": 9.0,
            "weight": 400,
            "axis_weight": 400,
            "spacing_em": 0.0,
        },
        "XX": {
            "transform": "translate(5.07 150.57)",
            "region": (4, 72, 125, 171),
            "family": "Inter-ExtraBold",
            "size": 80.0,
            "weight": 700,
            "axis_weight": 800,
            "spacing_em": -0.03,
        },
    },
    "black_white": {
        "Brand/Trademark": {
            "transform": "translate(6.05 74.87)",
            "region": (5, 60, 190, 82),
            "family": "Inter-Regular",
            "size": 9.0,
            "weight": 400,
            "axis_weight": 400,
            "spacing_em": 0.0,
        },
        "Model identifier": {
            "transform": "translate(196.48 74.87)",
            "region": (190, 60, 268, 82),
            "family": "Inter-Regular",
            "size": 9.0,
            "weight": 400,
            "axis_weight": 400,
            "spacing_em": 0.0,
        },
        "XX": {
            "transform": "translate(4.8 150.92)",
            "region": (4, 72, 125, 171),
            "family": "Inter-ExtraBold",
            "size": 80.0,
            "weight": 700,
            "axis_weight": 800,
            "spacing_em": -0.03,
        },
    },
    "nested": {
        "XX": {
            "transform": "translate(10.39 46.65)",
            "region": (9, 5, 95, 57),
            "family": "Inter-ExtraBold",
            "size": 41.56,
            "weight": 700,
            "axis_weight": 800,
            "spacing_em": -0.02,
        },
    },
}

GEOMETRY_TOLERANCE = 0.4
FONT_SIZE_TOLERANCE = 0.05
SPACING_TOLERANCE_PX = 0.035
CENTER_TOLERANCE = 0.75
ANCHOR_TOLERANCE = 0.75


class LayoutValidationError(Exception):
    """A generated GARAN SVG failed layout or typography validation."""


@dataclass(frozen=True)
class TextMeasurement:
    field: str
    text: str
    x: float
    y: float
    width: float
    height: float
    center_x: float
    font_family: str
    font_size: float
    font_weight: int
    font_variation_settings: str
    font_style: str
    letter_spacing_px: float
    transform: str
    element_index: int


def _parser():
    return etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        remove_blank_text=False,
    )


def _load_tree(path: Path):
    try:
        tree = etree.parse(
            str(path),
            parser=_parser(),
        )
    except (OSError, etree.XMLSyntaxError) as exc:
        raise LayoutValidationError(
            f"Cannot parse SVG {path}: {exc}"
        ) from exc

    if tree.getroot().tag != f"{{{SVG_NS}}}svg":
        raise LayoutValidationError(
            f"Not an SVG: {path}"
        )

    return tree


def validate_variant(variant: str):
    if variant not in FIELD_CONFIG:
        raise LayoutValidationError(
            f"Unsupported SVG variant: {variant}"
        )


def _field_indices(
    reference_tree,
    variant: str,
) -> dict[str, int]:
    """
    Use source SVG indices.

    Changed XX transforms cannot break field discovery.
    """

    validate_variant(variant)

    texts = reference_tree.getroot().xpath(
        ".//svg:text",
        namespaces=NS,
    )

    indices = {}

    for name, config in FIELD_CONFIG[variant].items():
        found = [
            i
            for i, node in enumerate(texts)
            if node.get("transform") == config["transform"]
        ]

        if len(found) != 1:
            raise LayoutValidationError(
                f"Reference {variant}: cannot uniquely "
                f"identify {name}."
            )

        if "".join(
            texts[found[0]].itertext()
        ).strip() != name:
            raise LayoutValidationError(
                f"Reference {variant}: "
                f"unexpected placeholder {name}."
            )

        indices[name] = found[0]

    return indices


TRANSLATE_RE = re.compile(
    r"translate\(\s*"
    r"([-+]?\d+(?:\.\d+)?)\s+"
    r"([-+]?\d+(?:\.\d+)?)\s*\)"
)


def _parse_translate(
    value: str,
) -> tuple[float, float]:

    match = TRANSLATE_RE.fullmatch(
        value or ""
    )

    if not match:
        raise LayoutValidationError(
            f"Unexpected XX transform: {value!r}"
        )

    result = (
        float(match.group(1)),
        float(match.group(2)),
    )

    if not all(map(isfinite, result)):
        raise LayoutValidationError(
            "XX translation is not finite."
        )

    return result


def _clear_text(element):
    for node in element.iter():
        node.text = None

        if node is not element:
            node.tail = None


def _check_structure(
    reference_tree,
    generated_tree,
    variant,
    indices,
):
    """
    Compare exact XML, CSS and artwork.

    Ignore only permitted editable text and XX X translation.
    """

    before = deepcopy(reference_tree)
    after = deepcopy(generated_tree)

    old = before.getroot().xpath(
        ".//svg:text",
        namespaces=NS,
    )

    new = after.getroot().xpath(
        ".//svg:text",
        namespaces=NS,
    )

    if len(old) != len(new):
        raise LayoutValidationError(
            "SVG text element count changed."
        )

    if (
        before.getroot().get("viewBox")
        != after.getroot().get("viewBox")
    ):
        raise LayoutValidationError(
            "Original SVG viewBox changed."
        )

    for name, idx in indices.items():
        a, b = old[idx], new[idx]

        original_transform = a.get("transform")
        modified_transform = b.get("transform")

        if name == "XX":
            _, y_orig = _parse_translate(
                original_transform
            )

            _, y_new = _parse_translate(
                modified_transform
            )

            if abs(y_new - y_orig) > 1e-6:
                raise LayoutValidationError(
                    "XX vertical translation changed."
                )

            b.set(
                "transform",
                original_transform,
            )

        elif original_transform != modified_transform:
            raise LayoutValidationError(
                f"{name}: original transform changed."
            )

        _clear_text(a)
        _clear_text(b)

    original_bytes = etree.tostring(
        before.getroot(),
        method="c14n",
    )

    modified_bytes = etree.tostring(
        after.getroot(),
        method="c14n",
    )

    if original_bytes != modified_bytes:
        raise LayoutValidationError(
            "Unauthorized change to original SVG "
            "fonts, CSS, paths, QR or layout."
        )


# ==================================================
# CHROMIUM SVG MEASUREMENTS
# ==================================================

MEASUREMENT_SCRIPT = r"""
(index) => {
    const svg = document.querySelector('svg');

    const element = svg?.querySelectorAll('text')[index];

    if (!element) {
        throw new Error(
            'SVG text node missing at index ' + index
        );
    }

    const bbox = element.getBBox();

    const root = svg.getScreenCTM();
    const item = element.getScreenCTM();

    if (!root || !item) {
        throw new Error(
            'SVG transform matrix unavailable'
        );
    }

    const m = root.inverse().multiply(item);

    const corners = [
        [bbox.x, bbox.y],
        [bbox.x + bbox.width, bbox.y],
        [bbox.x, bbox.y + bbox.height],
        [bbox.x + bbox.width, bbox.y + bbox.height]
    ].map(([x, y]) => ({
        x: m.a * x + m.c * y + m.e,
        y: m.b * x + m.d * y + m.f
    }));

    const xs = corners.map(p => p.x);
    const ys = corners.map(p => p.y);

    const style = getComputedStyle(element);

    const x = Math.min(...xs);
    const right = Math.max(...xs);

    const weight =
        style.fontWeight === 'normal' ? 400 :
        style.fontWeight === 'bold' ? 700 :
        Number.parseFloat(style.fontWeight);

    const fontSize = Number.parseFloat(
        style.fontSize
    );

    const letterSpacing =
        style.letterSpacing === 'normal'
        ? 0
        : Number.parseFloat(style.letterSpacing);

    return {
        text: element.textContent.trim(),
        x,
        y: Math.min(...ys),
        width: right - x,
        height: Math.max(...ys) - Math.min(...ys),
        center_x: (x + right) / 2,
        font_family: style.fontFamily,
        font_size: fontSize,
        font_weight: weight,
        font_variation_settings: style.fontVariationSettings,
        font_style: style.fontStyle,
        letter_spacing_px: letterSpacing,
        transform: element.getAttribute('transform') || '',
        element_index: index
    };
}
"""


# ==================================================
# VARIABLE FONT AXIS PARSING
# ==================================================

def _extract_axes(
    value: str,
) -> dict[str, float]:
    """
    Parse computed font-variation-settings axis tuples.
    """

    axes = {}

    pattern = (
        r"['\"]([A-Za-z0-9]{4})['\"]"
        r"\s+([-+]?\d+(?:\.\d+)?)"
    )

    for axis, number in re.findall(
        pattern,
        value or "",
    ):
        axes[axis] = float(number)

    return axes


# ==================================================
# TYPOGRAPHY VALIDATION
# ==================================================

def _check_typography(
    field: TextMeasurement,
    spec: dict,
) -> None:

    values = (
        field.x,
        field.y,
        field.width,
        field.height,
        field.center_x,
        field.font_size,
        field.font_weight,
        field.letter_spacing_px,
    )

    if not all(map(isfinite, values)):
        raise LayoutValidationError(
            f"{field.field}: invalid CSS/geometry measurement."
        )

    if (
        not field.text
        or field.width <= 0
        or field.height <= 0
    ):
        raise LayoutValidationError(
            f"{field.field}: empty or invisible text."
        )

    families = [
        s.strip().strip("\"'").casefold()
        for s in field.font_family.split(",")
    ]

    if spec["family"].casefold() not in families:
        raise LayoutValidationError(
            f"{field.field}: expected CSS "
            f"{spec['family']}, "
            f"got {field.font_family}."
        )

    if (
        abs(field.font_size - spec["size"])
        > FONT_SIZE_TOLERANCE
    ):
        raise LayoutValidationError(
            f"{field.field}: font-size "
            f"{field.font_size}, expected {spec['size']}."
        )

    if field.font_weight != spec["weight"]:
        raise LayoutValidationError(
            f"{field.field}: CSS font-weight "
            f"{field.font_weight}, "
            f"expected {spec['weight']}."
        )

    if field.font_style != "normal":
        raise LayoutValidationError(
            f"{field.field}: unexpected font-style "
            f"{field.font_style}."
        )

    axes = _extract_axes(
        field.font_variation_settings
    )

    for axis, expected in (
        ("wght", spec["axis_weight"]),
        ("slnt", 0),
    ):
        if (
            axis not in axes
            or abs(axes[axis] - expected) > 0.01
        ):
            raise LayoutValidationError(
                f"{field.field}: "
                "font-variation-settings "
                f"{field.font_variation_settings!r}; "
                f"expected '{axis}' {expected}."
            )

    expected_spacing = (
        spec["spacing_em"] * spec["size"]
    )

    if (
        abs(field.letter_spacing_px - expected_spacing)
        > SPACING_TOLERANCE_PX
    ):
        raise LayoutValidationError(
            f"{field.field}: letter spacing "
            f"{field.letter_spacing_px}, "
            f"expected {expected_spacing:.3f}px."
        )

    left, top, right, bottom = spec["region"]

    if (
        field.x < left - GEOMETRY_TOLERANCE
        or field.y < top - GEOMETRY_TOLERANCE
        or field.x + field.width > right + GEOMETRY_TOLERANCE
        or field.y + field.height > bottom + GEOMETRY_TOLERANCE
    ):
        raise LayoutValidationError(
            f"{field.field}: text exceeds "
            f"{spec['region']}; "
            f"bounds=("
            f"{field.x:.2f},{field.y:.2f},"
            f"{field.width:.2f},{field.height:.2f})."
        )


# ==================================================
# RENDERED FONT FACE VALIDATION
# ==================================================

def _validate_font_faces(
    faces,
    field_name: str,
):
    """
    Reject fallback and clearly incorrect static Inter faces.

    Variable Inter fonts may report a generic PostScript
    family. Their applied axis is also checked via CSS.
    """

    if not faces:
        raise LayoutValidationError(
            f"{field_name}: no rendered font detected."
        )

    for face in faces:
        family = face.get(
            "familyName", ""
        ).strip().casefold()

        ps = face.get(
            "postScriptName", ""
        ).strip().casefold()

        names = (
            family + " " + ps
        ).replace(" ", "")

        if not (
            family == "inter"
            or family.startswith("inter-")
            or family.startswith("inter ")
        ):
            raise LayoutValidationError(
                f"{field_name}: non-Inter "
                f"rendered fallback: {face!r}"
            )

        if field_name == "XX":
            if (
                "regular" in names
                and "extrabold" not in names
            ):
                raise LayoutValidationError(
                    f"{field_name}: Inter Regular "
                    "face rendered instead of ExtraBold: "
                    f"{face!r}"
                )

        elif any(
            word in names
            for word in (
                "extrabold",
                "black",
                "semibold",
            )
        ):
            raise LayoutValidationError(
                f"{field_name}: non-Regular "
                f"Inter face rendered: {face!r}"
            )


# ==================================================
# CHROMIUM FONT INSPECTION
# ==================================================

def _verify_rendered_fonts(
    page,
    indices,
):
    """
    Use Chromium CDP to inspect fonts for editable nodes.
    """

    session = page.context.new_cdp_session(
        page
    )

    try:
        session.send("DOM.enable")
        session.send("CSS.enable")

        document = session.send(
            "DOM.getDocument",
            {
                "depth": -1,
                "pierce": True,
            },
        )

        nodes = session.send(
            "DOM.querySelectorAll",
            {
                "nodeId": document["root"]["nodeId"],
                "selector": "text",
            },
        ).get("nodeIds", [])

        if (
            not nodes
            or max(indices.values()) >= len(nodes)
        ):
            raise LayoutValidationError(
                "Chromium could not enumerate "
                "SVG text nodes."
            )

        for field_name, index in indices.items():
            found = session.send(
                "CSS.getPlatformFontsForNode",
                {
                    "nodeId": nodes[index],
                },
            ).get("fonts", [])

            faces = [
                face
                for face in found
                if face.get("glyphCount", 0) > 0
            ]

            _validate_font_faces(
                faces,
                field_name,
            )

    except LayoutValidationError:
        raise

    except PlaywrightError as exc:
        raise LayoutValidationError(
            "Unable to inspect real rendered fonts: "
            f"{exc}"
        ) from exc

    finally:
        session.detach()


# ==================================================
# MEASURE FIELDS
# ==================================================

def _measure(
    page,
    indices,
) -> list[TextMeasurement]:

    page.evaluate(
        "async () => { await document.fonts.ready; }"
    )

    _verify_rendered_fonts(
        page,
        indices,
    )

    values = []

    for name, index in indices.items():
        data = page.evaluate(
            MEASUREMENT_SCRIPT,
            index,
        )

        values.append(
            TextMeasurement(
                field=name,
                **data,
            )
        )

    return values


# ==================================================
# CHROMIUM LAUNCH AND SVG NAVIGATION
# ==================================================

def _browser_launch(playwright):
    args = {
        "headless": True,
    }

    if os.environ.get(
        "GARAN_CHROMIUM_EXECUTABLE"
    ):
        args["executable_path"] = (
            os.environ["GARAN_CHROMIUM_EXECUTABLE"]
        )

    return playwright.chromium.launch(
        **args
    )


def _navigate_svg(
    page,
    path: Path,
):
    if os.environ.get("GARAN_BROWSER_INLINE"):
        markup = path.read_text(
            encoding="utf-8"
        ).lstrip()

        markup = re.sub(
            r"^<\?xml[^>]*\?>",
            "",
            markup,
        )

        page.set_content(
            "<html><body>"
            + markup
            + "</body></html>",
            wait_until="domcontentloaded",
        )
    else:
        page.goto(
            path.as_uri(),
            wait_until="load",
        )


# ==================================================
# MEASURE REFERENCE AND GENERATED SVG
# ==================================================

def _measure_all(
    svg_path: Path,
    variant: str,
):

    validate_variant(variant)

    svg_path = Path(
        svg_path
    ).resolve()

    reference_path = (
        REFERENCE_TEMPLATES[variant].resolve()
    )

    original_tree = _load_tree(
        reference_path
    )

    generated_tree = _load_tree(
        svg_path
    )

    indices = _field_indices(
        original_tree,
        variant,
    )

    _check_structure(
        original_tree,
        generated_tree,
        variant,
        indices,
    )

    try:
        with sync_playwright() as playwright:
            browser = _browser_launch(
                playwright
            )

            try:
                page = browser.new_page()

                try:
                    _navigate_svg(
                        page,
                        reference_path,
                    )

                    original = _measure(
                        page,
                        indices,
                    )

                    _navigate_svg(
                        page,
                        svg_path,
                    )

                    generated = _measure(
                        page,
                        indices,
                    )

                finally:
                    page.close()

            finally:
                browser.close()

    except LayoutValidationError:
        raise

    except (
        PlaywrightError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise LayoutValidationError(
            f"Chromium measurement failed: {exc}"
        ) from exc

    return generated, original


# ==================================================
# PUBLIC MEASUREMENT FUNCTION
# ==================================================

def measure_svg_fields(
    svg_path: Path,
    variant: str,
) -> list[TextMeasurement]:
    """Compatibility with previous diagnostic scripts."""

    values, _ = _measure_all(
        svg_path,
        variant,
    )

    return values


# ==================================================
# FINAL GARAN VALIDATION
# ==================================================

def validate_label_layout(
    svg_path: Path,
    variant: str,
    placement_mode: str = "center",
) -> list[TextMeasurement]:
    """
    Validate generated SVG.

    The default alignment is center.

    Alternative modes:
    - official
    - right_align_preview
    """

    valid_modes = (
        "center",
        "official",
        "right_align_preview",
    )

    if placement_mode not in valid_modes:
        raise LayoutValidationError(
            f"Unsupported placement mode: {placement_mode}"
        )

    generated, original = _measure_all(
        svg_path,
        variant,
    )

    current = {
        item.field: item
        for item in generated
    }

    reference = {
        item.field: item
        for item in original
    }

    if set(current) != set(FIELD_CONFIG[variant]):
        raise LayoutValidationError(
            "Generated SVG editable fields mismatch."
        )

    for name, spec in FIELD_CONFIG[variant].items():
        item = current[name]
        basis = reference[name]

        _check_typography(
            item,
            spec,
        )

        if name != "XX":
            if (
                abs(item.x - basis.x) > ANCHOR_TOLERANCE
                or item.transform != spec["transform"]
            ):
                raise LayoutValidationError(
                    f"{name}: original anchor changed."
                )

        else:
            if placement_mode == "center":
                deviation = abs(
                    item.center_x - basis.center_x
                )

            elif placement_mode == "official":
                deviation = abs(
                    item.x - basis.x
                )

            else:
                deviation = abs(
                    (item.x + item.width)
                    - (basis.x + basis.width)
                )

            if deviation > CENTER_TOLERANCE:
                raise LayoutValidationError(
                    f"XX: {placement_mode} alignment "
                    f"failed; deviation={deviation:.3f}."
                )

    return generated
