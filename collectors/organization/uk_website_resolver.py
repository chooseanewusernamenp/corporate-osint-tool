from html.parser import HTMLParser
import ipaddress
from urllib.parse import parse_qs, unquote, urlsplit

import requests


class _SearchResultParser(HTMLParser):
    """Extract result links, with a fallback for changed search-page markup."""

    def __init__(self):
        super().__init__()
        self.links = []
        self._current_href = None
        self._current_text = []
        self._current_is_result = False

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return

        attributes = dict(attrs)
        href = attributes.get("href")
        if not href:
            return

        classes = attributes.get("class", "").split()
        self._current_href = href
        self._current_text = []
        self._current_is_result = "result__a" in classes

    def handle_data(self, data):
        if self._current_href is not None:
            self._current_text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._current_href is not None:
            self.links.append((
                self._current_href,
                " ".join(self._current_text).strip(),
                self._current_is_result
            ))
            self._current_href = None
            self._current_text = []
            self._current_is_result = False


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

    GENERIC_NAME_TOKENS = {
        "healthcare", "health", "medical", "medicine", "pharma",
        "pharmaceutical", "services", "service", "international",
        "industries", "industry", "systems", "solutions", "technology",
        "technologies", "global", "corporation", "corporate"
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; CorporateOSINT/1.0; "
                "+https://github.com/chooseanewusernamenp/corporate-osint-tool)"
            )
        })
        self.last_diagnostic = "Search has not been started"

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
    def _identity_phrase(cls, company_name):
        normalized = "".join(
            char.lower() if char.isalnum() else " "
            for char in (company_name or "")
        )
        return " ".join(
            token for token in normalized.split()
            if len(token) > 1 and token not in cls.LEGAL_SUFFIXES
        )

    @classmethod
    def _identity_tokens(cls, company_name):
        return set(cls._identity_phrase(company_name).split())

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
                return None, f"{domain}: HTTP {response.status_code}"

            final_url = response.url
            final_domain = self._domain_from_url(final_url)
            if not final_domain or self._is_excluded(final_domain):
                return None, f"{domain}: redirected to an excluded or invalid host"

            text = self._page_text(response.text)
            normalized_number = "".join(
                char for char in str(company_number or "").lower()
                if char.isalnum()
            )
            compact_page = "".join(
                char for char in text if char.isalnum()
            )

            if normalized_number and normalized_number in compact_page:
                return {
                    "url": final_url,
                    "confidence": 0.95,
                    "match": "registration_number"
                }, None

            normalized_page = " ".join(
                "".join(
                    char.lower() if char.isalnum() else " "
                    for char in text
                ).split()
            )
            identity_phrase = self._identity_phrase(company_name)
            tokens = self._identity_tokens(company_name)

            if identity_phrase and identity_phrase in normalized_page:
                return {
                    "url": final_url,
                    "confidence": 0.8,
                    "match": "full_company_name"
                }, None

            distinctive_tokens = {
                token for token in tokens
                if len(token) >= 5 and token not in self.GENERIC_NAME_TOKENS
            }
            matched_tokens = {
                token for token in distinctive_tokens if token in text
            }

            # A distinctive brand-name match is intentionally treated as a
            # possible website, not proof that the domain belongs to the
            # exact legal entity. PivotingEngine preserves that distinction.
            if matched_tokens:
                return {
                    "url": final_url,
                    "confidence": 0.55,
                    "match": "brand_name_only"
                }, None

            return None, f"{domain}: homepage does not contain company identifiers"

        except requests.RequestException as error:
            return None, f"{domain}: homepage request failed ({error.__class__.__name__})"

    def resolve(self, company_name, company_number):
        """Return a verified or explicitly low-confidence website candidate."""
        self.last_diagnostic = "No search performed"

        if not company_name or not company_number:
            self.last_diagnostic = "Company name or registration number is missing"
            return None

        # The exact query is preferred. A second query without the number is
        # useful when search engines rank registry pages above the company's
        # branded homepage. Any result still has to pass homepage validation.
        queries = [
            f'"{company_name}" "{company_number}" official website',
            f'"{company_name}" official website',
        ]
        seen_domains = set()
        rejected = []
        search_errors = []
        parsed_link_count = 0

        for query in queries:
            try:
                response = self.session.get(
                    self.SEARCH_URL,
                    params={"q": query},
                    timeout=self.TIMEOUT
                )
                response.raise_for_status()
            except requests.RequestException as error:
                search_errors.append(error.__class__.__name__)
                continue

            parser = _SearchResultParser()
            parser.feed(response.text)

            # Prefer links marked as search results. If the provider changes
            # its markup, fall back to external links and still apply filtering.
            links = sorted(parser.links, key=lambda item: not item[2])
            parsed_link_count += len(links)

            for href, _title, _is_result in links:
                candidate_url = self._search_result_url(href)
                domain = self._domain_from_url(candidate_url)

                if (
                    not domain
                    or domain in seen_domains
                    or self._is_excluded(domain)
                ):
                    continue

                seen_domains.add(domain)
                verified, reason = self._verify_homepage(
                    domain,
                    company_name,
                    company_number
                )

                if verified:
                    self.last_diagnostic = (
                        f"Candidate accepted: {domain}; "
                        f"identity match={verified['match']}"
                    )
                    return {
                        "url": verified["url"],
                        "confidence": verified["confidence"],
                        "search_url": response.url,
                        "identity_match": verified["match"],
                    }

                if reason:
                    rejected.append(reason)

                if len(seen_domains) >= self.MAX_CANDIDATES:
                    break

            if len(seen_domains) >= self.MAX_CANDIDATES:
                break

        if not seen_domains and not parsed_link_count:
            if search_errors:
                self.last_diagnostic = (
                    "Search requests failed: " + ", ".join(search_errors)
                )
            else:
                self.last_diagnostic = (
                    "Search pages returned no parseable links"
                )
        elif not seen_domains:
            self.last_diagnostic = (
                f"Parsed {parsed_link_count} search link(s), "
                "but found no eligible external website candidates"
            )
        elif rejected:
            self.last_diagnostic = (
                f"Checked {len(seen_domains)} candidate(s); "
                + "; ".join(rejected[:3])
            )
        else:
            self.last_diagnostic = (
                f"Checked {len(seen_domains)} candidate(s); none could be verified"
            )

        return None
