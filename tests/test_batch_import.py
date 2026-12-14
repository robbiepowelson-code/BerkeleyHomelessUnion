import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "smallclaims"))

import accounts
import fill_forms
import storage


class Upload(io.BytesIO):
    name = "test.csv"


class BatchImportTests(unittest.TestCase):
    def test_both_formats_produce_download_and_show_form_warnings(self):
        inputs = {
            "template": (
                b"plaintiff_name,plaintiff_street,defendant_name,is_public_entity,incident_date,claim_amount,claim_reason\n"
                b"Test Example,1 Example St,Test Defendant,FALSE,01/01/2026,100,Property damaged\n"
            ),
            "oakland": (
                b"Name,Address,Phone Number,Location of Injury,Date of Injury\n"
                b"Test Example,1 Example St,555-0100,Example St,01/01/2026\n"
            ),
        }
        for format_name, data in inputs.items():
            with self.subTest(format=format_name), tempfile.TemporaryDirectory() as directory:
                def upload(label, *args, **kwargs):
                    return Upload(data) if label == "Upload spreadsheet (CSV or XLSX)" else None

                with (
                    patch.object(storage, "load_cases", return_value=[]),
                    patch.object(storage, "primary_cases_dir", return_value=Path(directory)),
                    patch.object(storage, "capture_case_record"),
                    patch.object(accounts, "load_users", return_value={}),
                    patch.object(st, "file_uploader", side_effect=upload),
                    patch.object(fill_forms, "fill_fw003", side_effect=RuntimeError("test form failure")),
                ):
                    app = AppTest.from_file(str(ROOT / "smallclaims" / "app.py"), default_timeout=90).run()
                    self.assertFalse(app.exception)
                    if format_name == "oakland":
                        self.assertTrue(next(button for button in app.button if button.label == "Generate All Forms").disabled)
                        next(field for field in app.text_input if field.label == "Govt Claim Filed with City Clerk *").set_value("02/01/2026")
                        next(field for field in app.text_input if field.label == "Claim Amount ($) per client").set_value("100")
                        app.text_input(key="batch_def0_custom_name").set_value("City of Oakland")
                        next(field for field in app.text_area if field.label == "Claim reason template *").set_value("Property was damaged.")
                        app.run()
                    next(button for button in app.button if button.label == "Generate All Forms").click().run(timeout=90)
                    self.assertFalse(app.exception)
                    self.assertTrue(any("Generated forms for" in message.value for message in app.success))
                    self.assertTrue(any("FW-003 failed: test form failure" in message.value for message in app.warning))
                    self.assertTrue(any("Download All Clients" in button.label for button in app.get("download_button")))

    def test_missing_defendant_is_not_replaced_with_oakland(self):
        data = (
            b"plaintiff_name,plaintiff_street,incident_date,claim_amount,claim_reason\n"
            b"Test Example,1 Example St,01/01/2026,100,Property damaged\n"
        )
        def upload(label, *args, **kwargs):
            return Upload(data) if label == "Upload spreadsheet (CSV or XLSX)" else None

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(storage, "load_cases", return_value=[]),
            patch.object(storage, "primary_cases_dir", return_value=Path(directory)),
            patch.object(storage, "capture_case_record"),
            patch.object(accounts, "load_users", return_value={}),
            patch.object(st, "file_uploader", side_effect=upload),
        ):
            app = AppTest.from_file(str(ROOT / "smallclaims" / "app.py"), default_timeout=90).run()
            next(button for button in app.button if button.label == "Generate All Forms").click().run(timeout=90)
            self.assertFalse(app.exception)
            self.assertTrue(any("defendant.name is required" in item.value for item in app.text))
            self.assertFalse(any("Generated forms for" in item.value for item in app.success))


if __name__ == "__main__":
    unittest.main()
