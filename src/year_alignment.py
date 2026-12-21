"""Measure the painted number rather than its advance width or character count."""
from lxml import etree

from label_generator import locate_editable_fields

# Left edge of the calendar stroke in the two pinned full-label viewBoxes.
CALENDAR_LEFT = {"colour": 121.47 - 0.25, "black_white": 121.20 - 0.25}
VIEW_WIDTH = 269.29
LABEL_MM = 95
GAP_MM = 2.0  # Estimate from guide illustrations, not a normative tolerance.
TOLERANCE_MM = 0.35


# Nested is a digital banner. Its gap is measured in SVG units, never mm.
NESTED_WIDTH = 368.5
NESTED_CALENDAR = 70.87 - 0.25
NESTED_GAP = 9.0


def nested_gap(image):
    scale = image.width / NESTED_WIDTH
    box = (round(3 * scale), round(4 * scale),
           int(NESTED_CALENDAR * scale), round(52 * scale))
    return NESTED_CALENDAR - ink_right(image, box, scale)


def gap_mm(image, variant):
    """Read the isolated years region of a full-page grayscale render."""
    edge = CALENDAR_LEFT[variant]
    scale = image.width / VIEW_WIDTH
    box = (round(4 * scale), round(image.height * 0.295),
           int(edge * scale), round(image.height * 0.56))
    return (edge - ink_right(image, box, scale)) * LABEL_MM / VIEW_WIDTH


def ink_right(image, box, scale):
    ink = image.crop(box).point(lambda value: 255 if value < 128 else 0)
    bounds = ink.getbbox()
    if not bounds:
        raise ValueError("No visible year digits")
    return (box[0] + bounds[2]) / scale


def verify_gap(image, variant):
    if variant == "nested":
        measured = nested_gap(image)
        if abs(measured - NESTED_GAP) > 0.5:
            raise ValueError(f"nested: unexpected calendar gap {measured:.2f} SVG units")
        return measured
    measured = gap_mm(image, variant)
    if abs(measured - GAP_MM) > TOLERANCE_MM:
        raise ValueError(f"{variant}: unexpected calendar gap {measured:.2f} mm")
    return measured


def align_staged_years(path, variant, image):
    """Change only the first tspan x in an unpublished, validated SVG."""
    if variant == "nested":
        shift = nested_gap(image) - NESTED_GAP
    else:
        shift = (gap_mm(image, variant) - GAP_MM) * VIEW_WIDTH / LABEL_MM
    tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True))
    years = locate_editable_fields(tree, variant, False)["XX"]
    if years[0].get("x") != "0":
        raise ValueError("Expected the original years tspan")
    x = f"{shift:.6f}"
    years[0].set("x", x)
    tree.write(str(path), encoding="UTF-8", xml_declaration=True)
    return x
