import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from print_checks import find_inkscape


class TestInkscape(unittest.TestCase):
    @patch("print_checks.sys.platform", "win32")
    @patch("print_checks.shutil.which", return_value=None)
    def test_windows_default_outside_path(self, which):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "Program Files"
            exe = directory / "Inkscape" / "bin" / "inkscape.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            with patch.dict(os.environ, {"ProgramFiles": str(directory)}, clear=True):
                self.assertEqual(find_inkscape(), str(exe))
                cli = exe.with_suffix(".com")
                cli.touch()
                self.assertEqual(find_inkscape(), str(cli))

    @patch.dict(os.environ, {"GARAN_INKSCAPE": '"custom path/inkscape.exe"'})
    @patch("print_checks.shutil.which", return_value="resolved")
    def test_override(self, which):
        self.assertEqual(find_inkscape(), "resolved")
        which.assert_called_once_with("custom path/inkscape.exe")

    @patch.dict(os.environ, {"GARAN_INKSCAPE": "nonexistent"})
    @patch("print_checks.shutil.which", return_value=None)
    def test_invalid_override(self, which):
        with self.assertRaisesRegex(FileNotFoundError, "Invalid GARAN_INKSCAPE"):
            find_inkscape()

    @patch.dict(os.environ, {}, clear=True)
    @patch("print_checks.shutil.which", return_value=None)
    def test_missing(self, which):
        with self.assertRaisesRegex(FileNotFoundError, "Inkscape not found"):
            find_inkscape()
