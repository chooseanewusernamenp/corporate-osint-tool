import unittest
from unittest.mock import Mock

from collectors.organization.uk_website_resolver import UKWebsiteResolver


class UKWebsiteResolverTests(unittest.TestCase):
    def test_returns_candidate_when_company_number_is_present_on_homepage(self):
        search_response = Mock()
        search_response.url = "https://html.duckduckgo.com/html/?q=test"
        search_response.text = (
            '<a class="result__a" '
            'href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.co.uk%2F">'
            'Example Widgets</a>'
        )
        search_response.raise_for_status.return_value = None

        homepage_response = Mock()
        homepage_response.status_code = 200
        homepage_response.url = "https://example.co.uk/"
        homepage_response.text = (
            "<html><body>Example Widgets Limited "
            "Company registration number 01234567</body></html>"
        )

        resolver = UKWebsiteResolver()
        resolver.session.get = Mock(
            side_effect=[search_response, homepage_response]
        )

        result = resolver.resolve("Example Widgets Limited", "01234567")

        self.assertEqual(result["url"], "https://example.co.uk/")
        self.assertEqual(result["confidence"], 0.9)

    def test_does_not_return_unverified_candidate(self):
        search_response = Mock()
        search_response.url = "https://html.duckduckgo.com/html/?q=test"
        search_response.text = (
            '<a class="result__a" '
            'href="https://example.co.uk/">Example</a>'
        )
        search_response.raise_for_status.return_value = None

        homepage_response = Mock()
        homepage_response.status_code = 200
        homepage_response.url = "https://example.co.uk/"
        homepage_response.text = "<html><body>Unrelated website</body></html>"

        resolver = UKWebsiteResolver()
        resolver.session.get = Mock(
            side_effect=[search_response, homepage_response]
        )

        self.assertIsNone(
            resolver.resolve("Example Widgets Limited", "01234567")
        )

    def test_excludes_registry_and_social_domains(self):
        self.assertTrue(
            UKWebsiteResolver._is_excluded("find-and-update.company-information.service.gov.uk")
        )
        self.assertTrue(
            UKWebsiteResolver._is_excluded("www.linkedin.com")
        )
        self.assertFalse(
            UKWebsiteResolver._is_excluded("example.co.uk")
        )


if __name__ == "__main__":
    unittest.main()
