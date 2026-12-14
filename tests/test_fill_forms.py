import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from smallclaims import fill_forms


class FillFormsTests(unittest.TestCase):
    def test_generated_pdfs_keep_template_page_sizes(self):
        case = {
            "plaintiff": {"name": "Test Example", "street": "1 Example St", "city": "Oakland"},
            "defendant": fill_forms.DEFENDANT_DEFAULTS["city_of_oakland"],
            "claim": {
                "amount": "100",
                "reason": "Property damaged.",
                "incident_date": "01/01/2026",
                "govt_claim_filed_date": "02/01/2026",
            },
            "fee_waiver": {"basis": "5c"},
        }
        root = Path(__file__).resolve().parents[1] / "smallclaims"
        with tempfile.TemporaryDirectory() as directory:
            for name, fill in (("sc100", fill_forms.fill_sc100), ("fw001", fill_forms.fill_fw001)):
                with self.subTest(form=name):
                    template = root / "templates" / f"{name}.pdf"
                    output = Path(directory) / f"{name}.pdf"
                    fill(case, str(template), str(output), str(root / "field_meta" / f"{name}_fields.json"))
                    with fitz.open(template) as original, fitz.open(output) as generated:
                        self.assertEqual(len(original), len(generated))
                        for original_page, generated_page in zip(original, generated):
                            self.assertEqual(original_page.rect, generated_page.rect)

    def test_sc112a_does_not_receive_damages_calculation(self):
        case = {
            "plaintiff": {"name": "Jane Doe"},
            "defendant": fill_forms.DEFENDANT_DEFAULTS["city_of_oakland"],
            "claim": {
                "amount": "1000",
                "reason": "Property was destroyed during a sweep.",
                "incident_date": "01/01/2024",
                "govt_claim_filed_date": "01/15/2024",
                "damages_calculation": "Clothing $500 + emotional distress $500",
            },
            "filing": {"filing_date": "02/01/2024"},
        }

        with patch.object(fill_forms, "_write_pdf") as write_pdf:
            fill_forms.fill_sc112a(case, "template.pdf", "output.pdf")

        values = write_pdf.call_args.args[2]
        self.assertNotIn(
            "SC-112A[0].Page1[0].List3[0].Lic[0].FillText12[0]",
            values,
        )


if __name__ == "__main__":
    unittest.main()
