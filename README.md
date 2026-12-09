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
- IP enrichment (RDAP network ownership, ASN, reverse DNS and hosting-provider hints)
- Certificate transparency collection
- Entity normalization
- Relationship mapping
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
.venv\\Scripts\\Activate.ps1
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
