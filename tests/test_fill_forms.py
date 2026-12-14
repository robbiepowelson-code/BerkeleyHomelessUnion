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
    def test_sc100_uses_answers_instead_of_assumptions(self):
        root = Path(__file__).resolve().parents[1] / "smallclaims"
        case = {
            "plaintiff": {"name": "Test Example", "city": "Oakland"},
            "defendant": {"name": "Test Company", "agent_name": "Test Agent", "agent_title": "Manager"},
            "additional_defendants": [{"name": "Another Defendant"}],
            "claim": {
                "amount": "$2,500.00", "reason": "Property damaged.", "incident_date": "01/01/2026",
                "is_public_entity": False, "attorney_fee_dispute": None,
                "sc100_section5_reason": "a", "venue_zip": "94601",
            },
            "filing": {"demanded_payment": False, "demand_explanation": "No contact information."},
        }
        meta = root / "field_meta" / "sc100_fields.json"
        with patch.object(fill_forms, "_write_pdf") as write_pdf, patch.object(fill_forms, "_append_pdf"):
            fill_forms.fill_sc100(case, "template.pdf", "output.pdf", str(meta))
        values = write_pdf.call_args.args[2]
        self.assertEqual(values["SC-100[0].Page2[0].List2[0].item2[0].DefendantName2[0]"], "Test Agent")
        self.assertEqual(values["SC-100[0].Page2[0].List2[0].item2[0].DefendantJob1[0]"], "Manager")
        self.assertNotEqual(values["SC-100[0].Page2[0].List2[0].item2[0].Checkbox4[0]"], "/Off")
        self.assertEqual(values["SC-100[0].Page3[0].List6[0].item6[0].ZipCode1[0]"], "94601")
        for field in ("Checkbox60",):
            self.assertEqual(values[f"SC-100[0].Page3[0].List7[0].item7[0].{field}[0]"], "/Off")
            self.assertEqual(values[f"SC-100[0].Page3[0].List7[0].item7[0].{field}[1]"], "/Off")
        self.assertNotEqual(values["SC-100[0].Page3[0].List8[0].item8[0].Checkbox61[1]"], "/Off")
        self.assertNotEqual(values["SC-100[0].Page4[0].List10[0].li10[0].Checkbox63[1]"], "/Off")
        self.assertNotEqual(values["SC-100[0].Page3[0].List4[0].Item4[0].Checkbox50[1]"], "/Off")
        self.assertEqual(values["SC-100[0].Page3[0].List4[0].Item4[0].FillField2[0]"], "No contact information.")

        case["claim"]["amount"] = "2500.01"
        with patch.object(fill_forms, "_write_pdf") as write_pdf, patch.object(fill_forms, "_append_pdf"):
            fill_forms.fill_sc100(case, "template.pdf", "output.pdf", str(meta))
        values = write_pdf.call_args.args[2]
        self.assertEqual(values["SC-100[0].Page4[0].List10[0].li10[0].Checkbox63[0]"], "/Off")
        self.assertEqual(values["SC-100[0].Page4[0].List10[0].li10[0].Checkbox63[1]"], "/Off")

        case["filing"]["confirm_large_claim_eligibility"] = True
        with patch.object(fill_forms, "_write_pdf") as write_pdf, patch.object(fill_forms, "_append_pdf"):
            fill_forms.fill_sc100(case, "template.pdf", "output.pdf", str(meta))
        self.assertNotEqual(write_pdf.call_args.args[2]["SC-100[0].Page4[0].List10[0].li10[0].Checkbox63[0]"], "/Off")

    def test_sc100_attachment_keeps_full_narrative_and_calculation(self):
        root = Path(__file__).resolve().parents[1] / "smallclaims"
        case = {
            "plaintiff": {"name": "Test Example", "city": "Oakland"},
            "defendant": {"name": "Test Defendant"},
            "claim": {
                "amount": "100", "incident_date": "01/01/2026",
                "reason": ("Long narrative. " * 120) + "FINAL FACT.",
                "reason_attachment": "Extra details & context.",
                "damages_calculation": "Tent $60 + clothes $40.",
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "sc100.pdf"
            fill_forms.fill_sc100(
                case, str(root / "templates" / "sc100.pdf"), str(output),
                str(root / "field_meta" / "sc100_fields.json"),
            )
            with fitz.open(output) as document:
                attachment = "\n".join(page.get_text() for page in document[6:])
        self.assertIn("FINAL FACT.", " ".join(attachment.split()))
        self.assertIn("Extra details & context.", attachment)
        self.assertIn("Tent $60 + clothes $40.", attachment)

    def test_sc100_rejects_attachment_that_exceeds_one_sheet(self):
        with self.assertRaisesRegex(ValueError, "exceeds one sheet"):
            fill_forms._sc100_item3_attachment({"reason": "Long narrative. " * 1000})

    def test_subpoena_requires_case_specific_explanations(self):
        case = {
            "plaintiff": {"name": "Test Example"},
            "defendant": {"name": "Test Agency"},
            "subpoena": {"requests": ["Records from the incident"]},
        }
        with tempfile.TemporaryDirectory() as directory:
            output = str(Path(directory) / "attachment.pdf")
            with self.assertRaisesRegex(ValueError, "good cause"):
                fill_forms._render_sc107_attachment_pages(case, output)
            case["subpoena"].update({
                "good_cause": "These records describe the incident.",
                "materiality": "They identify what property was taken.",
            })
            fill_forms._render_sc107_attachment_pages(case, output)
            with fitz.open(output) as document:
                text = " ".join(page.get_text() for page in document)
            self.assertIn("These records describe the incident.", text)
            self.assertNotIn("cannot be obtained by any other means", text)

    def test_validation_rejects_bad_amounts_dates_and_incomplete_ranges(self):
        case = {
            "plaintiff": {"name": "Test Example", "city": "Oakland"},
            "defendant": {"name": "Test Defendant"},
            "claim": {"amount": "100", "reason": "Property damaged.", "incident_date": "01/01/2026"},
        }
        for amount in ("abc", "-5", "0", "1,23", "NaN"):
            with self.subTest(amount=amount):
                case["claim"]["amount"] = amount
                with self.assertRaises(ValueError):
                    fill_forms.validate_case(case)
        case["claim"].update({"amount": "100", "incident_date": "", "date_started": "02/01/2026", "date_through": "01/01/2026"})
        with self.assertRaises(ValueError):
            fill_forms.validate_case(case)
        case["claim"].update({"date_through": "02/02/2026"})
        fill_forms.validate_case(case)
        case["claim"]["is_public_entity"] = True
        with self.assertRaises(ValueError):
            fill_forms.validate_case(case)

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
                        self.assertEqual(len(original) + (1 if name == "sc100" else 0), len(generated))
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
