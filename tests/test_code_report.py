import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import excel_reader as reader
import report_generator as reports
from main import register_excel_errors


class CodeReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "products.xlsx"
        self.book = load_workbook(reader.DEFAULT_EXCEL_PATH)
        self.sheet = self.book["Products"]
        self.sheet["A2"] = "001-20"

    def read(self):
        self.book.save(self.path)
        return reader.read_products(self.path)

    def test_code_and_legacy_header(self):
        for heading in ("Code", "SKU"):
            self.sheet["A1"] = heading
            self.assertEqual(self.read().products[0].code, "001-20")

    def test_conflicting_headers(self):
        self.sheet["A1"] = "Code"
        self.sheet["H1"] = "SKU"
        with self.assertRaisesRegex(reader.ExcelReaderError, "Duplicate column"):
            self.read()

    def test_duplicate_code(self):
        self.sheet.append(["001-20", "Example", "Model", 5, "YES", "YES", "YES"])
        self.assertIn("Duplicate Code", self.read().errors[0]["error"])

    def test_excel_report(self):
        self.sheet.append(["002", "Example", "Invalid", 2, "YES", "YES", "YES"])
        report = reports.GenerationReport()
        report.add_success(code="001-20", brand="=1+1", model="A", years="10",
                           generated_files={}, face_binding=True)
        register_excel_errors(self.read(), report)
        with patch.object(reports, "REPORTS_DIR", self.folder / "reports"):
            path = reports.save_generation_report(report)["xlsx"]
        self.assertEqual(list(path.parent.iterdir()), [path])
        sheet = load_workbook(path).active
        self.assertEqual(tuple(c.value for c in sheet[4]), reports.HEADERS)
        self.assertEqual([sheet[c].value for c in ("B2", "D2", "F2")], [2, 1, 1])
        self.assertEqual(sheet["A5"].value, "001-20")
        self.assertEqual(sheet["B5"].data_type, "s")
        self.assertIsNotNone(sheet["E5"].comment)
        self.assertEqual([c.value for c in sheet[6][:5]], ["002", "Example", "Invalid", "2", "FAILED"])
        self.assertIn("Row 3", sheet["F6"].value)
        self.assertTrue(sheet["G6"].is_date)
        self.assertEqual(sheet.auto_filter.ref, "A4:G6")
        self.assertFalse(any(c.hyperlink for row in sheet for c in row))

    def test_three_columns(self):
        self.sheet.delete_cols(5, 3)
        self.sheet.delete_cols(3)
        self.sheet.append(["002", "Brand", 2])
        result = self.read()
        self.assertTrue(result.compact)
        product, = result.products
        self.assertEqual(product.model_identifier, "001-20")
        self.assertIsNone(product.producer_guarantee_confirmed)
        self.assertEqual(result.errors[0]["model"], "002")

    def test_partial_eligibility_rejected(self):
        self.sheet.delete_cols(6, 2)
        with self.assertRaises(reader.ExcelReaderError):
            self.read()

    def test_full_input_keeps_confirmations(self):
        self.sheet["C2"] = "Manufacturer-Model"
        self.assertEqual(self.read().products[0].model_identifier, "Manufacturer-Model")
        self.sheet["E2"] = "NO"
        result = self.read()
        self.assertFalse(result.products)
        self.assertIn("confirmed", result.errors[0]["error"])
