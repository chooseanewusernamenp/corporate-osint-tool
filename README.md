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
- ReportLab (PDF investigation reports)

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
The interface displays the active collector and live entity/relationship counts. After collection finishes, use **Download PDF Report** to export a structured English report containing the organization profile, associated people and organizations, domain and network infrastructure, relationships, source evidence, collector diagnostics, conflicts and limitations. A running investigation can be stopped between collector operations; partial results are saved. The graph uses compact entity icons and an organic relationship layout.
Existing JSON investigations in `data/investigations/` remain available in the
saved-investigations list. Data stays on the local machine.

FastAPI API documentation is available locally at `http://127.0.0.1:8000/api/docs`.

## Investigation reports

The workspace can generate an English PDF report for any saved investigation that is no longer running. Reports are generated from the saved JSON record and include the available organization, person, organization-association, domain, IP, DNS, email-security, relationship, evidence, diagnostics and conflict data. Missing sections are explicitly marked as unavailable or empty; older investigations without collector diagnostics are identified as such. The report also explains source-coverage and attribution limitations. The PDF is generated on demand and is not stored separately; the original JSON remains the machine-readable investigation record.

Install the PDF dependency with the other packages:

```bash
python -m pip install -r requirements.txt
```

## Interface customization

The interface is split into separate files so that layout, colors, graph behavior
and icons can be changed independently.

| File or folder | What it controls | Change it when you want to… |
|---|---|---|
| `web/templates/index.html` | Page structure and loaded assets | Add, remove or rearrange interface sections; change which CSS/JS files or libraries are loaded |
| `web/static/css/style.css` | Layout and component styling shared by all themes | Change spacing, panel sizes, typography, borders, buttons, forms, responsive layout or inspector formatting |
| `web/static/themes/graphite.css` | Dark-theme color variables | Change the dark theme's background, panels, text, borders and accent colors |
| `web/static/themes/paper.css` | Light-theme color variables | Change the light theme's background, panels, text, borders and accent colors |
| `web/static/config/theme.json` | Theme selection, entity colors and inspector icon mappings | Set the default theme, add a theme, change entity colors or choose icons shown in the entity inspector |
| `web/static/js/graph.js` | Cytoscape graph rendering, graph layout, node sizes and graph-node icon mapping | Change graph spacing, node sizes, edges, graph behavior or which icon file is used for each entity type |
| `web/static/icons/` | Image/SVG assets used as graph-node or inspector icons | Replace an icon's artwork while keeping its filename and path |
| `web/static/js/app.js` | Interface behavior and API interaction | Change investigation launch, filters, theme switching, polling, selection, legend or inspector behavior |
| `web/app.py` | FastAPI routes and static-file serving | Change backend API endpoints or how the interface is served |
| `web/runner.py` | Runs the investigation pipeline for requests from the interface | Change how a UI-launched investigation is started and monitored |

### Where to change common things

- **Panel sizes, spacing, fonts, buttons and general appearance:** edit
  `style.css`.
- **Dark or light theme colors:** edit the matching file in `web/static/themes/`.
- **Colors assigned to Organization, Person, Domain, IP, etc.:** edit
  `entity_colors` in `theme.json`.
- **Icons beside entity details in the inspector:** edit `icons` in
  `theme.json`. Values can be Lucide icon names or paths such as
  `/static/icons/my-icon.svg`.
- **Icons drawn inside graph nodes:** edit the `icons` mapping in
  `graph.js`. Organization and Person currently use the SVG files in
  `web/static/icons/`; the other types are inline SVG paths in that file.
  Keep the asset URL and filename in sync if you replace or rename a file.
- **Graph layout, node size, icon size, edge appearance and labels:** edit the
  Cytoscape styles and layout options in `graph.js`.
- **What happens when buttons are clicked, filters change or an investigation
  starts:** edit `app.js`.
- **The actual HTML sections and their element IDs:** edit `index.html`.

The available themes include `graphite`, `paper`, `final` and `glitchwave`. The
`glitchwave` theme uses a dark green-black base with teal, hot pink, coral and
acid-yellow accents, plus restrained text glow. It keeps the DotGothic16 pixel
font, including graph labels. To add another theme, create a CSS file in
`web/static/themes/` and register its name and path in the `themes` object in
`theme.json`. The shared component rules remain in `style.css`; theme files
should mainly define CSS variables and small theme-specific overrides.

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
