import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "smallclaims"))

import accounts
import extra_streamlit_components
import storage


class FakeCookies:
    def __init__(self, **kwargs):
        pass

    def get(self, name):
        return "example-case" if name == "bhu_claimant_case" else None

    def set(self, *args, **kwargs):
        pass

    def delete(self, *args, **kwargs):
        pass


class CaseAccessTests(unittest.TestCase):
    def test_only_signed_in_officer_can_restore_cookie_and_signout_clears_case(self):
        case = {
            "internal_case_number": "example-case",
            "plaintiff": {"name": "Test Example", "street": "1 Example St"},
            "claim": {"amount": "100", "reason": "Property damaged.", "incident_date": "01/01/2026"},
        }
        users = {"officer": {"org": "berkeley"}}
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(storage, "load_cases", return_value=[(Path(directory) / "case.json", case)]) as load_cases,
            patch.object(storage, "primary_cases_dir", return_value=Path(directory)),
            patch.object(storage, "save_case"),
            patch.object(accounts, "load_users", return_value=users),
            patch.object(extra_streamlit_components, "CookieManager", FakeCookies),
        ):
            app = AppTest.from_file(str(ROOT / "smallclaims" / "app.py"), default_timeout=30).run()
            self.assertFalse(app.exception)
            self.assertFalse(load_cases.called)
            self.assertFalse(any(field.label == "Identifier code" for field in app.text_input))
            self.assertFalse(any(field.value == "Test Example" for field in app.text_input))

            app.session_state["bhu_admin_user"] = "officer"
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any(field.value == "Test Example" for field in app.text_input))

            app.button(key="portal_signout").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(any(field.value == "Test Example" for field in app.text_input))

    def test_no_public_account_bootstrap(self):
        with (
            patch.object(accounts, "load_users", return_value={}),
            patch.object(extra_streamlit_components, "CookieManager", FakeCookies),
        ):
            for name in ("app.py", "admin.py"):
                with self.subTest(app=name):
                    app = AppTest.from_file(str(ROOT / "smallclaims" / name), default_timeout=30).run()
                    self.assertFalse(app.exception)
                    self.assertFalse(any("Create admin account" in button.label for button in app.button))

    def test_changing_organization_ends_officer_session(self):
        users = {"officer": {"org": "berkeley"}, "other": {"org": "santa_rosa"}}
        with (
            patch.object(storage, "load_cases", return_value=[]),
            patch.object(accounts, "load_users", return_value=users),
            patch.object(extra_streamlit_components, "CookieManager", FakeCookies),
        ):
            for name, state_key in (("app.py", "bhu_admin_user"), ("admin.py", "bhu_user")):
                with self.subTest(app=name):
                    app = AppTest.from_file(str(ROOT / "smallclaims" / name), default_timeout=30)
                    app.session_state[state_key] = "officer"
                    app.query_params["org"] = "santa_rosa"
                    app.run()
                    self.assertFalse(app.exception)
                    self.assertNotIn(state_key, app.session_state)

    def test_save_failure_is_reported_instead_of_claiming_success(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(storage, "primary_cases_dir", return_value=Path(directory)),
            patch.object(storage, "save_case", side_effect=OSError("test storage failure")),
            patch.object(accounts, "load_users", return_value={}),
            patch.object(extra_streamlit_components, "CookieManager", FakeCookies),
        ):
            app = AppTest.from_file(str(ROOT / "smallclaims" / "app.py"), default_timeout=30).run()
            app.text_input(key="manual_name").set_value("Test Example")
            next(button for button in app.button if "Save Progress" in button.label).click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("Could not save this draft" in message.value for message in app.error))
            self.assertFalse(any("Progress saved" in message.value for message in app.success))


if __name__ == "__main__":
    unittest.main()
