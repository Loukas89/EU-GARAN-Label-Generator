"""Check rendered QR symbols and produce a separate, actual-size print proof."""
from io import BytesIO
from math import hypot
import os
from pathlib import Path
import subprocess
import shutil
import sys
from tempfile import TemporaryDirectory

from xml.etree import ElementTree as ET

from PIL import Image
import zxingcpp
from year_alignment import verify_gap
from exporter import validate_svg_file
from font_validator import get_font_files

QR_URL = "https://europa.eu/youreurope/commercial-guarantee-durability"
PAGE_MM = (95, 100)


def verify_qr(image):
    """Measure all four sides of the decoded symbol, excluding the quiet zone."""
    codes = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
    if len(codes) != 1 or codes[0].text.rstrip("/") != QR_URL:
        raise ValueError("Missing, ambiguous or incorrect GARAN QR code")
    pos = codes[0].position
    corners = [pos.top_left, pos.top_right, pos.bottom_right, pos.bottom_left]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        mm = hypot((a.x - b.x) * PAGE_MM[0] / image.width,
                   (a.y - b.y) * PAGE_MM[1] / image.height)
        if mm < 20:
            raise ValueError(f"QR side measures only {mm:.2f} mm at 95 x 100 mm")


def render_label(page, variant):
    """Render full labels at 12 px/mm and Nested at 6 px per viewBox unit."""
    width, height = (2211, 340) if variant == "nested" else (1140, 1200)
    original = page.viewport_size
    try:
        page.set_viewport_size({"width": width, "height": height})
        # The root can be inline or a standalone SVG. Size only the test view.
        svg = page.locator("svg")
        svg.evaluate("""(s, [w, h]) => {
            s.style.width = w + 'px';
            s.style.height = h + 'px';
        }""", [width, height])
        with Image.open(BytesIO(svg.screenshot())) as image:
            return image.convert("L")
    finally:
        if original:
            page.set_viewport_size(original)


def check_browser_qr(page):
    verify_qr(render_label(page, "black_white"))


def verify_pdf(path, *, aligned=False):
    import pymupdf

    with pymupdf.open(path) as doc:
        if len(doc) != 1:
            raise ValueError("Expected one PDF page")
        page = doc[0]
        for dimension, expected in zip((page.rect.width, page.rect.height), PAGE_MM):
            if abs(dimension * 25.4 / 72 - expected) > 0.01:
                raise ValueError("Expected a 95 x 100 mm PDF page")
        sizes = set()
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if not span["text"].strip():
                        continue
                    size = round(span["size"])
                    face = {9: "Inter-Regular", 80: "Inter-ExtraBold"}.get(size)
                    if abs(size - span["size"]) > 0.02 or span["font"] != face:
                        raise ValueError(f"Unexpected PDF typography: {span['font']} {span['size']} pt")
                    sizes.add(size)
        if sizes != {9, 80}:
            raise ValueError("Cannot verify editable PDF font sizes")
        pixels = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
        image = Image.frombytes("L", (pixels.width, pixels.height), pixels.samples)
        verify_qr(image)
        if aligned:
            verify_gap(image, "black_white")


def _proof_environment(folder):
    """Resolve the template's exact family alias only inside the Inkscape child."""
    config = ET.Element("fontconfig")
    directories = {path.parent.resolve() for path in get_font_files()}
    for directory in sorted(directories):
        ET.SubElement(config, "dir").text = directory.as_posix()
    ET.SubElement(config, "cachedir").text = (folder / "cache").as_posix()
    rule = ET.SubElement(config, "match", target="pattern")
    test = ET.SubElement(rule, "test", name="family", compare="eq")
    ET.SubElement(test, "string").text = "Inter-ExtraBold"
    family = ET.SubElement(rule, "edit", name="family", mode="assign")
    ET.SubElement(family, "string").text = "Inter"
    weight = ET.SubElement(rule, "edit", name="weight", mode="assign")
    ET.SubElement(weight, "const").text = "extrabold"
    path = folder / "fonts.conf"
    ET.ElementTree(config).write(path, encoding="utf-8", xml_declaration=True)
    return dict(os.environ, FONTCONFIG_FILE=str(path))


def find_inkscape() -> str:
    """Resolve the CLI before launching it, including default Windows installs."""
    override = os.environ.get("GARAN_INKSCAPE", "").strip().strip('"')
    if override:
        executable = shutil.which(os.path.expandvars(override))
        if not executable:
            raise FileNotFoundError(
                f"Invalid GARAN_INKSCAPE ({override}). Set it to the full executable path."
            )
        return executable

    if sys.platform == "win32":
        roots = [os.environ.get(name) for name in
                 ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.extend([str(Path(local) / "Programs"), local])
        for root in filter(None, roots):
            for folder in ("bin", ""):
                for name in ("inkscape.com", "inkscape.exe"):
                    candidate = Path(root) / "Inkscape" / folder / name
                    if candidate.is_file():
                        return str(candidate)

    executable = shutil.which("inkscape")
    if executable:
        return executable
    raise FileNotFoundError(
        "Inkscape not found. Install Inkscape from https://inkscape.org/ "
        "or set GARAN_INKSCAPE to its full executable path. "
        "For SVG only, omit --print-pdf."
    )


def export_print_proof(source: Path, *, aligned=False) -> Path:
    """Use only the staged monochrome label. Never edit a published SVG."""
    executable = find_inkscape()
    pdf = source.with_suffix(".pdf")
    tree = validate_svg_file(source, "0 0 269.29 283.46")
    root = tree.getroot()
    root.set("width", "95mm")
    root.set("height", "100mm")
    with TemporaryDirectory(dir=source.parent) as tmp:
        sized = Path(tmp) / "proof.svg"
        tree.write(str(sized), encoding="UTF-8", xml_declaration=True)
        proof = sized.with_suffix(".pdf")
        subprocess.run(
            [executable, str(sized.resolve()),
             "--export-area-page", f"--export-filename={proof.resolve()}"],
            check=True, timeout=60, env=_proof_environment(Path(tmp).resolve()),
        )
        if not proof.is_file():
            raise RuntimeError(f"Inkscape ran but produced no PDF ({executable})")
        verify_pdf(proof, aligned=aligned)
        os.replace(proof, pdf)
    return pdf
