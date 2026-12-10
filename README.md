# Corporate OSINT Tool

Automated corporate OSINT investigation pipeline with a local interactive graph interface.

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
- Local web interface with an interactive entity graph
- Start investigations from the interface, resolve and select registry candidates, monitor live collector progress, and stop a running investigation between collector operations
- Explore a single relationship-driven, icon-based graph with an organic layout; filter IP nodes (hide all, show the 12 most connected, or show all). DNS record nodes are hidden by default and can be enabled in the entity-type filter.
- Filters by entity type, depth and search term, plus an option to hide Certificate Transparency results
- Entity attributes, extensions, relationships, evidence and preserved conflicts
- Editable CSS themes and icon configuration

## Technologies
- Python
- FastAPI and Uvicorn (local server)
- HTML, CSS and JavaScript
- Cytoscape.js (graph visualization)
- Lucide (interface icons)
- JSON (investigation storage and theme configuration)

## Installation

Create a virtual environment if you do not already have one:

```bash
python -m venv venv
```

On Windows PowerShell, activate it with:

```powershell
.\venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
source venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

For United Kingdom registry lookups, set the `COMPANIES_HOUSE_API_KEY`
environment variable before running the collection pipeline. Norway registry
lookups use the public Brønnøysundregistrene API.

## Run data collection

```bash
python main.py
```

The investigation is saved as a JSON file in `data/investigations/`.

## Run the local interface

Start the local interface:

```bash
python -m uvicorn web.app:app --reload
```

Open `http://127.0.0.1:8000` in your browser. You can start a new investigation
from the **New Investigation** panel by entering an organization name,
registration number, domain, or a combination. If the registry search returns
multiple candidates, select the intended organization(s) before collection.
The interface displays the active collector and live entity/relationship counts. A running investigation can be stopped between collector operations; partial results are saved. The graph uses compact entity icons and an organic relationship layout.
Existing JSON investigations in `data/investigations/` remain available in the
saved-investigations list. Data stays on the local machine.

FastAPI API documentation is available locally at `http://127.0.0.1:8000/api/docs`.

## Interface customization

- Main layout and component styling: `web/static/css/style.css`
- Theme stylesheets: `web/static/themes/`
- Theme names, icon mappings and graph entity colors: `web/static/config/theme.json`
- Graph rendering and graph-specific styles: `web/static/js/graph.js`
- Interface behavior: `web/static/js/app.js`
- HTML structure: `web/templates/index.html`

The default themes are `graphite` and `paper`. Add another CSS file and
register its path in `theme.json` to make it selectable. Icon names use the
Lucide icon set; mappings are kept in the same JSON configuration. Images and
icons can also be referenced by local paths or external URLs where appropriate.

Cytoscape.js and Lucide are currently loaded from public CDNs. For a fully
offline interface, their distribution files can be stored under
`web/static/vendor/` and the script references in `index.html` changed to
local paths. Google Fonts are also external; the interface has fallback fonts.

## External data sources and limitations

IP geolocation is retrieved from [ipwho.is](https://ipwho.is/). Its free endpoint
allows up to 1,000 lookups per day per client IP. City-level locations and
coordinates are approximate and must not be interpreted as physical addresses.
Registry, DNS, RDAP, ASN and certificate-transparency results depend on the
availability and coverage of their external sources.
