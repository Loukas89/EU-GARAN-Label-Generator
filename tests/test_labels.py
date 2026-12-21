import os
import sys
import unittest
from dataclasses import replace
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import label_generator as gen
import layout_validator as layout
from print_checks import verify_qr, verify_pdf, export_print_proof
import main
from main import prepare_label
from report_generator import GenerationReport
from year_alignment import verify_gap
from validator import Product

PRODUCT = Product("DEMO-001", "Example Brand", "MODEL-001", "3", True, True, True)


class TestLabels(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_all_fields_and_anchors(self):
        for years in ("3", "5", "10", "15"):
            product = replace(PRODUCT, warranty_years=years)
            files = gen.generate_product_labels(product, self.folder)
            self.assertEqual(set(files), {"colour", "black_white", "nested"})
            for key, path in files.items():
                reference = gen.load_template(key)
                current = layout._load_tree(path)
                indices = layout._field_indices(reference, key)
                layout._check_structure(reference, current, key, indices)
                fields = gen.locate_editable_fields(current, key, False)
                expected = {"XX": years}
                if key != "nested":
                    expected.update({"Brand/Trademark": product.brand,
                                     "Model identifier": product.model_identifier})
                self.assertEqual({k: gen.get_text_content(v) for k, v in fields.items()}, expected)

    def test_moved_years_rejected(self):
        tree = gen.load_template("nested")
        changed = deepcopy(tree)
        gen.locate_editable_fields(changed, "nested")["XX"].set("transform", "translate(12 46.65)")
        with self.assertRaises(layout.LayoutValidationError):
            layout._check_structure(tree, changed, "nested", layout._field_indices(tree, "nested"))
        with self.assertRaises(gen.LabelGenerationError):
            gen.generate_label(PRODUCT, "nested", self.folder, placement_mode="center")

    def test_modified_input_rejected(self):
        path = gen.TEMPLATE_DIR / gen.TEMPLATES["nested"]["filename"]
        local = self.folder / path.name
        local.write_bytes(path.read_bytes().replace(b"#034ea2", b"#000000"))
        with patch.object(gen, "TEMPLATE_DIR", self.folder):
            with self.assertRaisesRegex(gen.LabelGenerationError, "Unexpected template"):
                gen.load_template("nested")

    def test_artwork_change_rejected(self):
        original = gen.load_template("colour")
        changed = deepcopy(original)
        changed.getroot().set("width", "95mm")
        with self.assertRaises(gen.LabelGenerationError):
            gen.verify_integrity(original, changed, "colour")

    def test_wrong_weight_rejected(self):
        for name in ("XX", "Brand/Trademark"):
            with self.assertRaises(layout.LayoutValidationError):
                layout._validate_font_faces([{"familyName": "Inter", "postScriptName": "Inter-Bold"}], name)

    def test_year_face_retry_is_strict(self):
        page = unittest.mock.Mock()
        wrong = layout.YearFaceError("Inter-Bold")
        with patch.object(layout, "_resolve_year_face", return_value=True), \
                patch.object(layout, "_verify_rendered_fonts", side_effect=wrong) as check:
            with self.assertRaises(layout.YearFaceError):
                layout._measure(page, {"XX": 0})
            self.assertEqual(check.call_count, 2)

    def test_no_local_extrabold_fails(self):
        with patch.object(layout, "_resolve_year_face", return_value=False), \
                patch.object(layout, "_verify_rendered_fonts",
                             side_effect=layout.YearFaceError("Inter-Bold")):
            with self.assertRaisesRegex(layout.LayoutValidationError, "static Inter ExtraBold"):
                layout._measure(unittest.mock.Mock(), {"XX": 0})

    def test_year_offset_cannot_move_other_fields(self):
        tree = gen.load_template("colour")
        changed = deepcopy(tree)
        fields = gen.locate_editable_fields(changed, "colour")
        fields["XX"][0].set("x", "15")
        idx = layout._field_indices(tree, "colour")
        layout._check_structure(tree, changed, "colour", idx, "15")
        with self.assertRaises(layout.LayoutValidationError):
            layout._check_structure(tree, changed, "colour", idx, "14")
        fields["XX"][0].set("y", "2")
        with self.assertRaises(layout.LayoutValidationError):
            layout._check_structure(tree, changed, "colour", idx, "15")

    def test_code_filenames(self):
        files = gen.generate_product_labels(replace(PRODUCT, code="0048-01020"), self.folder)
        self.assertEqual({p.name for p in files.values()}, {
            "0048-01020_GARAN_PRINT.svg", "0048-01020_GARAN_WEB.svg",
            "0048-01020_GARAN_NESTED.svg",
        })

    def test_wrong_nested_gap_rejected(self):
        image = Image.new("L", (2211, 340), 255)
        image.paste(0, (70, 100, 210, 280))
        with self.assertRaisesRegex(ValueError, "calendar gap"):
            verify_gap(image, "nested")

    @unittest.skipUnless(os.getenv("GARAN_INTEGRATION"), "Requires Chromium, Inter and Inkscape")
    def test_published_files_and_report(self):
        dirs = {key: self.folder / path.name for key, path in main.OUTPUT_DIRECTORIES.items()}
        report = GenerationReport()
        with patch.object(main, "OUTPUT_DIR", self.folder), patch.dict(main.OUTPUT_DIRECTORIES, dirs):
            with layout.validation_page() as page:
                for pdf in (False, True):
                    self.assertTrue(main.process_product(PRODUCT, report, page, print_pdf=pdf))
                    expected = {"print/DEMO-001_GARAN_PRINT.svg", "web/DEMO-001_GARAN_WEB.svg",
                                "web_nested/DEMO-001_GARAN_NESTED.svg"}
                    if pdf:
                        expected.add("print/DEMO-001_GARAN_PRINT_CMYK.pdf")
                    reported = report.products[-1].generated_files
                    self.assertEqual(set(reported.values()), {str(self.folder / f) for f in expected})
                    self.assertEqual({p.relative_to(self.folder).as_posix()
                                      for p in self.folder.rglob("*") if p.is_file()}, expected)

    def test_wrong_gap_rejected(self):
        image = Image.new("L", (1140, 1200), 255)
        image.paste(0, (50, 400, 200, 520))
        with self.assertRaisesRegex(ValueError, "calendar gap"):
            verify_gap(image, "black_white")

    def test_missing_qr_rejected(self):
        with self.assertRaises(ValueError):
            verify_qr(Image.new("L", (950, 1000), 255))

    @unittest.skipUnless(os.getenv("GARAN_INTEGRATION"), "Requires Chromium, Inter and Inkscape")
    def test_batch(self):
        with layout.validation_page() as page:
            for years in ("3", "5", "10", "15"):
                product = replace(PRODUCT, warranty_years=years)
                files = gen.generate_product_labels(product, self.folder)
                for key, path in files.items():
                    prepare_label(path, key, page, aligned=True)
                source = files["black_white"]
                before = source.read_bytes()
                from cmyk import export_cmyk
                proof = export_print_proof(source, aligned=True)
                verify_pdf(proof)
                original = proof.read_bytes()
                verify_pdf(export_cmyk(proof, aligned=True), aligned=True)
                self.assertEqual(original, proof.read_bytes())
                self.assertEqual(before, source.read_bytes())
            bad = replace(PRODUCT, model_identifier="W" * 40)
            path = gen.generate_label(bad, "colour", self.folder)
            with self.assertRaisesRegex(layout.LayoutValidationError, "exceeds"):
                layout.validate_label_layout(path, "colour", page=page)
