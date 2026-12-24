from html.parser import HTMLParser
import ipaddress
from urllib.parse import parse_qs, unquote, urlsplit

import requests


class _SearchResultParser(HTMLParser):
    """Extract result links from DuckDuckGo's HTML search page."""

    def __init__(self):
        super().__init__()
        self.links = []
        self._current_href = None
        self._current_text = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return

        attributes = dict(attrs)
        classes = attributes.get("class", "").split()
        href = attributes.get("href")

        if href and "result__a" in classes:
            self._current_href = href
            self._current_text = []

    def handle_data(self, data):
        if self._current_href is not None:
            self._current_text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._current_href is not None:
            self.links.append((
                self._current_href,
                " ".join(self._current_text).strip()
            ))
            self._current_href = None
            self._current_text = []


class UKWebsiteResolver:
    SEARCH_URL = "https://html.duckduckgo.com/html/"
    TIMEOUT = 12
    MAX_CANDIDATES = 8

    EXCLUDED_DOMAINS = {
        "duckduckgo.com",
        "google.com",
        "bing.com",
        "yahoo.com",
        "companieshouse.gov.uk",
        "find-and-update.company-information.service.gov.uk",
        "gov.uk",
        "linkedin.com",
        "facebook.com",
        "instagram.com",
        "x.com",
        "twitter.com",
        "wikipedia.org",
        "crunchbase.com",
        "opencorporates.com",
        "endole.co.uk",
        "zoominfo.com",
    }

    LEGAL_SUFFIXES = {
        "limited", "ltd", "plc", "llp", "llc", "company", "co",
        "the", "uk", "group", "holdings"
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; CorporateOSINT/1.0; "
                "+https://github.com/chooseanewusernamenp/corporate-osint-tool)"
            )
        })

    @staticmethod
    def _domain_from_url(value):
        try:
            parsed = urlsplit(value)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                return None

            host = parsed.hostname.rstrip(".").lower()
            if host.startswith("www."):
                host = host[4:]

            if "." not in host or len(host) > 253:
                return None

            try:
                address = ipaddress.ip_address(host)
                if not address.is_global:
                    return None
            except ValueError:
                if host == "localhost" or host.endswith(
                    (".localhost", ".local", ".internal", ".test")
                ):
                    return None

            return host
        except (TypeError, ValueError):
            return None

    @classmethod
    def _is_excluded(cls, domain):
        return any(
            domain == excluded or domain.endswith("." + excluded)
            for excluded in cls.EXCLUDED_DOMAINS
        )

    @staticmethod
    def _search_result_url(href):
        parsed = urlsplit(href)

        if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
            destination = parse_qs(parsed.query).get("uddg", [None])[0]
            if destination:
                return unquote(destination)

        if href.startswith("//"):
            return "https:" + href

        return href

    @classmethod
    def _identity_tokens(cls, company_name):
        normalized = "".join(
            char.lower() if char.isalnum() else " "
            for char in (company_name or "")
        )
        return {
            token for token in normalized.split()
            if len(token) > 1 and token not in cls.LEGAL_SUFFIXES
        }

    @staticmethod
    def _page_text(html):
        class TextParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.parts = []

            def handle_data(self, data):
                self.parts.append(data)

        parser = TextParser()
        parser.feed(html[:1_000_000])
        return " ".join(parser.parts).lower()

    def _verify_homepage(self, domain, company_name, company_number):
        homepage = f"https://{domain}/"

        try:
            response = self.session.get(
                homepage,
                timeout=self.TIMEOUT,
                allow_redirects=True
            )
            if response.status_code >= 400:
                return None

            final_url = response.url
            final_domain = self._domain_from_url(final_url)
            if not final_domain or self._is_excluded(final_domain):
                return None

            text = self._page_text(response.text)
            normalized_number = "".join(
                char for char in str(company_number or "").lower()
                if char.isalnum()
            )
            compact_page = "".join(
                char for char in text if char.isalnum()
            )

            if normalized_number and normalized_number in compact_page:
                return final_url, 0.9

            tokens = self._identity_tokens(company_name)
            if tokens and all(token in text for token in tokens):
                return final_url, 0.75

        except requests.RequestException:
            return None

        return None

    def resolve(self, company_name, company_number):
        """Return a website only when its homepage contains company identifiers."""
        if not company_name or not company_number:
            return None

        query = f'"{company_name}" "{company_number}" official website'

        try:
            response = self.session.get(
                self.SEARCH_URL,
                params={"q": query},
                timeout=self.TIMEOUT
            )
            response.raise_for_status()
        except requests.RequestException:
            return None

        parser = _SearchResultParser()
        parser.feed(response.text)

        seen_domains = set()

        for href, _title in parser.links:
            candidate_url = self._search_result_url(href)
            domain = self._domain_from_url(candidate_url)

            if (
                not domain
                or domain in seen_domains
                or self._is_excluded(domain)
            ):
                continue

            seen_domains.add(domain)
            verified = self._verify_homepage(
                domain,
                company_name,
                company_number
            )

            if verified:
                website_url, confidence = verified
                return {
                    "url": website_url,
                    "confidence": confidence,
                    "search_url": response.url,
                }

            if len(seen_domains) >= self.MAX_CANDIDATES:
                break

        return None
