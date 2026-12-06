
import os
import requests


class TargetResolver:

    BRREG_URL = "https://data.brreg.no/enhetsregisteret/api"
    COMPANIES_HOUSE_URL = (
        "https://api.company-information.service.gov.uk"
    )

    def resolve(
        self,
        name=None,
        registration_number=None,
        country=None
    ):
        candidates = {}
        warnings = []

        name = name.strip() if name else None
        registration_number = (
            registration_number.strip()
            if registration_number else None
        )
        country = country.strip().upper() if country else None

        if not any((name, registration_number)):
            raise ValueError(
                "Organization name or registration number is required"
            )

        if country and country not in ("GB", "NO"):
            raise ValueError(
                f"Unsupported registry country: {country}"
            )

        countries = [country] if country else ["GB", "NO"]

        for code in countries:

            if code == "GB":
                self._resolve_uk(
                    name,
                    registration_number,
                    candidates,
                    warnings
                )

            elif code == "NO":
                self._resolve_no(
                    name,
                    registration_number,
                    candidates,
                    warnings
                )

        return list(candidates.values()), warnings

    def _add_candidate(
        self,
        candidates,
        country,
        number,
        name,
        status=None,
        address=None,
        matched_by=None
    ):
        if not number:
            return

        key = f"{country}:{number}"

        if key not in candidates:
            candidates[key] = {
                "country": country,
                "registration_number": str(number),
                "name": name,
                "status": status,
                "address": address,
                "matched_by": []
            }

        candidate = candidates[key]

        if matched_by and matched_by not in candidate["matched_by"]:
            candidate["matched_by"].append(matched_by)

        if not candidate["name"] and name:
            candidate["name"] = name

    def _resolve_uk(
        self,
        name,
        number,
        candidates,
        warnings
    ):
        api_key = os.getenv("COMPANIES_HOUSE_API_KEY")

        if not api_key:
            warnings.append(
                "Companies House API key is not configured"
            )
            return

        auth = (api_key, "")

        if name:
            try:
                response = requests.get(
                    f"{self.COMPANIES_HOUSE_URL}/search/companies",
                    params={
                        "q": name,
                        "items_per_page": 10
                    },
                    auth=auth,
                    timeout=20
                )
                response.raise_for_status()

                for item in response.json().get("items", []):
                    address = item.get("address_snippet")

                    self._add_candidate(
                        candidates,
                        "GB",
                        item.get("company_number"),
                        item.get("title"),
                        item.get("company_status"),
                        address,
                        "name"
                    )

            except requests.RequestException as e:
                warnings.append(
                    f"Companies House name search failed: {e}"
                )

        if number:
            try:
                response = requests.get(
                    f"{self.COMPANIES_HOUSE_URL}/company/{number}",
                    auth=auth,
                    timeout=20
                )

                if response.status_code == 404:
                    return

                response.raise_for_status()
                data = response.json()

                address = data.get(
                    "registered_office_address", {}
                )

                self._add_candidate(
                    candidates,
                    "GB",
                    data.get("company_number"),
                    data.get("company_name"),
                    data.get("company_status"),
                    address,
                    "registration_number"
                )

            except requests.RequestException as e:
                warnings.append(
                    f"Companies House number lookup failed: {e}"
                )

    def _resolve_no(
        self,
        name,
        number,
        candidates,
        warnings
    ):
        if name:
            try:
                response = requests.get(
                    f"{self.BRREG_URL}/enheter",
                    params={
                        "navn": name,
                        "size": 10
                    },
                    headers={"Accept": "application/json"},
                    timeout=20
                )
                response.raise_for_status()

                items = (
                    response.json()
                    .get("_embedded", {})
                    .get("enheter", [])
                )

                for item in items:
                    address = item.get("forretningsadresse", {})

                    self._add_candidate(
                        candidates,
                        "NO",
                        item.get("organisasjonsnummer"),
                        item.get("navn"),
                        None,
                        address,
                        "name"
                    )

            except requests.RequestException as e:
                warnings.append(
                    f"Brreg name search failed: {e}"
                )

        if number:
            try:
                response = requests.get(
                    f"{self.BRREG_URL}/enheter/{number}",
                    headers={"Accept": "application/json"},
                    timeout=20
                )

                if response.status_code == 404:
                    return

                response.raise_for_status()
                data = response.json()

                self._add_candidate(
                    candidates,
                    "NO",
                    data.get("organisasjonsnummer"),
                    data.get("navn"),
                    None,
                    data.get("forretningsadresse"),
                    "registration_number"
                )

            except requests.RequestException as e:
                warnings.append(
                    f"Brreg number lookup failed: {e}"
                )
