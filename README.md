# Corporate OSINT Tool

Automated corporate OSINT investigation pipeline.

## Supported jurisdictions
- United Kingdom (GB)
- Norway (NO)

## Features
- Organization information collection
- Person and officer collection
- Domain and DNS reconnaissance
- Email security checks (SPF, DMARC and common DKIM selectors)
- IP enrichment (approximate geolocation, RDAP network ownership, ASN, network prefixes, reverse DNS and hosting-provider hints)
- Certificate transparency collection
- Common entity normalization and deduplication
- Conflict detection and preservation of alternative values
- Relationship mapping and structural validation
- Automated pivoting (maximum depth: 2)

## Technologies
- Python
- JSON

## Installation

```bash
python -m venv .venv
```

On Windows PowerShell, activate it with:

```powershell
.venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
source .venv/bin/activate
```

Then install dependencies:

```bash
pip install -r requirements.txt
```

For United Kingdom registry lookups, set the `COMPANIES_HOUSE_API_KEY`
environment variable before running the application. Norway registry lookups
use the public Brønnøysundregistrene API.

## Run

```bash
python main.py
```

The investigation is saved as a JSON file in `data/investigations/`.

## External data sources and limitations

IP geolocation is retrieved from [ipwho.is](https://ipwho.is/). Its free endpoint
allows up to 1,000 lookups per day per client IP. City-level locations and
coordinates are approximate and must not be interpreted as physical addresses.
Registry, DNS, RDAP, ASN and certificate-transparency results depend on the
availability and coverage of their external sources.
