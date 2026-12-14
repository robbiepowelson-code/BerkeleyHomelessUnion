import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "smallclaims"))

import accounts
import storage


class ManualIntakeTests(unittest.TestCase):
    def test_date_range_and_full_summary_reach_sc100(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(storage, "load_cases", return_value=[]),
            patch.object(storage, "primary_cases_dir", return_value=Path(directory)),
            patch.object(storage, "save_case"),
            patch.object(accounts, "load_users", return_value={}),
        ):
            app = AppTest.from_file(str(ROOT / "smallclaims" / "app.py"), default_timeout=90).run()
            app.checkbox(key="manual_date_range").check().run()
            app.text_input(key="manual_name").set_value("Test Example")
            app.text_input(key="manual_city").set_value("Oakland")
            app.text_input(key="manual_date_start").set_value("01/01/2026")
            app.text_input(key="manual_date_end").set_value("01/02/2026")
            app.text_input(key="manual_claim_amount").set_value("100")
            app.text_input(key="manual_def0_custom_name").set_value("Test Defendant")
            app.text_area(key="manual_claim_reason").set_value(("Fact " * 250) + "FINAL FACT.")
            app.radio(key="manual_gov_claim_needed").set_value("No")
            app.radio(key="manual_fw_basis").set_value("5c — Cannot afford fees")
            app.run()
            next(button for button in app.button if button.label == "Generate Forms").click().run(timeout=90)
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            case = json.loads(app.session_state["manual_generated_case_json"])
            self.assertEqual(case["claim"]["incident_date"], "")
            self.assertEqual(case["claim"]["date_started"], "01/01/2026")
            self.assertEqual(case["claim"]["date_through"], "01/02/2026")
            self.assertFalse(case["claim"]["is_public_entity"])
            with fitz.open(stream=app.session_state["manual_generated_pdfs"]["SC-100"], filetype="pdf") as document:
                text = " ".join(page.get_text() for page in document[6:])
            self.assertIn("FINAL FACT.", " ".join(text.split()))


if __name__ == "__main__":
    unittest.main()
