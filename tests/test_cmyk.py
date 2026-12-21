from pathlib import Path
import sys
import unittest

import pikepdf as pk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cmyk import _process


class TestCMYK(unittest.TestCase):
    def setUp(self):
        self.pdf = pk.new()
        self.addCleanup(self.pdf.close)
        self.page = self.pdf.add_blank_page()
        self.page.Contents = self.pdf.make_stream(b"1 1 1 rg 0 0 0 RG /QR Do")
        self.form = self.pdf.make_stream(b"0.003922 0.003922 0.003922 rg")
        self.form.Subtype = pk.Name.Form
        self.page.Resources.XObject = pk.Dictionary(QR=self.form)

    def test_nested_ink_and_stroke(self):
        _process(self.pdf, True)
        _process(self.pdf, False)
        self.assertIn(b"0 0 0 1 k", self.form.read_bytes())
        self.assertIn(b"0 0 0 1 K", self.page.Contents.read_bytes())
        self.assertIn(b"0 0 0 0 k", self.page.Contents.read_bytes())

    def test_reject_coloured_input(self):
        self.form.write(b"0 0 1 rg")
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            _process(self.pdf, True)

    def test_nested_rgb_after_conversion(self):
        _process(self.pdf, True)
        self.form.write(b"0 0 0 rg")
        with self.assertRaisesRegex(ValueError, "Residual"):
            _process(self.pdf, False)

    def test_reject_rich_black(self):
        self.page.Contents = self.pdf.make_stream(b"0.1 0 0 1 k")
        with self.assertRaisesRegex(ValueError, "process ink"):
            _process(self.pdf, True)
