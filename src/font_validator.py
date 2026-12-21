
import os
from pathlib import Path

from fontTools.ttLib import TTFont, TTCollection


class FontValidationError(Exception):
    """Raised when required Inter font weights are unavailable."""


REQUIRED_WEIGHTS = {
    400: "Inter Regular",
    800: "Inter ExtraBold",
}


def get_windows_font_directories():
    """Return standard Windows font installation directories."""

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    localappdata = Path(
        os.environ.get("LOCALAPPDATA", "")
    )

    directories = [windir / "Fonts"]

    if str(localappdata) != ".":
        directories.append(
            localappdata / "Microsoft" / "Windows" / "Fonts"
        )

    return [path for path in directories if path.is_dir()]


def get_font_files():
    """Find locally installed TrueType and OpenType files."""

    extensions = {".ttf", ".otf", ".ttc"}
    files = set()

    directories = get_windows_font_directories()
    if os.name != "nt":
        directories.extend([Path.home() / ".fonts", Path.home() / ".local/share/fonts",
                            Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
                            Path.home() / "Library/Fonts", Path("/Library/Fonts")])
    if os.environ.get("GARAN_FONT_DIR"):
        directories.append(Path(os.environ["GARAN_FONT_DIR"]))
    for directory in directories:
        for path in directory.rglob("*"):
            if path.suffix.lower() in extensions:
                files.add(path)

    return sorted(files)


def get_font_names(font):
    """Extract family names from OpenType metadata."""

    names = set()
    name_table = font["name"]

    for record in name_table.names:
        if record.nameID not in (1, 4, 6, 16):
            continue

        try:
            names.add(record.toUnicode().lower())
        except (UnicodeError, ValueError):
            continue

    return names


def inspect_font(font):
    """Identify whether a font supports Inter and its weights."""

    names = get_font_names(font)

    if not any(
        "inter" == name
        or name.startswith("inter ")
        or name.startswith("inter-")
        for name in names
    ):
        return set()

    if "OS/2" in font and font["OS/2"].fsSelection & 1:
        return set()

    weights = set()

    if "OS/2" in font:
        weights.add(int(font["OS/2"].usWeightClass))

    if "fvar" in font:
        for axis in font["fvar"].axes:
            if axis.axisTag == "wght":
                for weight in REQUIRED_WEIGHTS:
                    if (
                        axis.minValue
                        <= weight
                        <= axis.maxValue
                    ):
                        weights.add(weight)

    return weights


def inspect_font_file(path):
    """Inspect single fonts and TrueType collections."""

    found = set()

    try:
        if path.suffix.lower() == ".ttc":
            collection = TTCollection(str(path), lazy=True)
            try:
                for font in collection.fonts:
                    found.update(inspect_font(font))
            finally:
                collection.close()
        else:
            font = TTFont(str(path), lazy=True)
            try:
                found.update(inspect_font(font))
            finally:
                font.close()

    except (OSError, KeyError, ValueError):
        return set()

    return found


def validate_inter_installation():
    """
    Verify that locally accessible Inter font files
    provide the required Regular and ExtraBold weights.
    """

    available_weights = set()

    for font_path in get_font_files():
        available_weights.update(
            inspect_font_file(font_path)
        )

        if all(
            weight in available_weights
            for weight in REQUIRED_WEIGHTS
        ):
            break

    missing = [
        description
        for weight, description in REQUIRED_WEIGHTS.items()
        if weight not in available_weights
    ]

    if missing:
        raise FontValidationError(
            "Required fonts not found: "
            + ", ".join(missing)
            + ". Install the official Inter font family "
            "before generating labels."
        )

    return True
