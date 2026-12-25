import unittest

from web.runner import extract_registration_number


class RegistrationNumberFallbackTests(unittest.TestCase):
    def test_uk_company_number_is_kept_as_text_without_length_assumptions(self):
        candidate = {
            "country": "GB",
            "name": "Example Limited",
            "company_number": "SC123456",
        }
        self.assertEqual(extract_registration_number(candidate), "SC123456")

    def test_norwegian_organization_number_is_kept_as_text(self):
        candidate = {
            "country": "NO",
            "name": "Example AS",
            "organisasjonsnummer": "912345678",
        }
        self.assertEqual(extract_registration_number(candidate), "912345678")

    def test_falls_back_to_nested_selected_organization_attributes(self):
        candidate = {
            "country": "GB",
            "name": "Example Limited",
            "organization": {
                "attributes": {
                    "registration_number": "00012345",
                }
            },
        }
        self.assertEqual(extract_registration_number(candidate), "00012345")

    def test_returns_none_when_no_country_appropriate_number_exists(self):
        candidate = {
            "country": "NO",
            "name": "Example AS",
            "company_number": "SC123456",
        }
        self.assertIsNone(extract_registration_number(candidate))


if __name__ == "__main__":
    unittest.main()
