"""Generate a human-readable PDF report from a saved investigation."""
import json
import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether,
)
from reportlab import rl_config


def _register_fonts():
    """Use ReportLab's bundled Vera fonts for broad Unicode coverage."""
    font_dir = Path(rl_config.TTFSearchPath[0]) if rl_config.TTFSearchPath else None
    candidates = []
    if font_dir:
        candidates.append(font_dir)
    candidates.append(Path(__file__).resolve().parents[1] / "venv" / "Lib" / "site-packages" / "reportlab" / "fonts")
    for directory in candidates:
        regular = directory / "Vera.ttf"
        bold = directory / "VeraBd.ttf"
        if regular.is_file() and bold.is_file():
            if "ReportVera" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("ReportVera", str(regular)))
                pdfmetrics.registerFont(TTFont("ReportVera-Bold", str(bold)))
                pdfmetrics.registerFontFamily("ReportVera", normal="ReportVera", bold="ReportVera-Bold")
            return "ReportVera", "ReportVera-Bold"
    return "Helvetica", "Helvetica-Bold"

def _label(key):
    text = str(key).replace("_", " ").strip().capitalize()
    return f"{text}:"  # colon included, clean plain text

def _display(value, _nested=False):
    """Render native or JSON-serialized structured data as readable report text."""
    if value is None or value == "" or value == [] or value == {}:
        return "Not available"

    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(stripped)
            except (TypeError, ValueError):
                parsed = value
            if isinstance(parsed, (dict, list)):
                return _display(parsed, _nested=_nested)

        # Present ISO timestamps as human-readable dates, without JSON punctuation.
        try:
            parsed_date = datetime.fromisoformat(stripped.replace("Z", "+00:00"))
            if len(stripped) >= 10 and stripped[4:5] == "-":
                return (
                    parsed_date.strftime("%d %b %Y, %H:%M:%S")
                    if "T" in stripped or " " in stripped
                    else parsed_date.strftime("%d %b %Y")
                )
        except ValueError:
            pass
        return value

    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            # Skip empty fields inside nested records (like appointed_on: null)
            if _nested and (item is None or item == "" or item == [] or item == {}):
                continue
            lines.append(f"{_label(key)}: {_display(item, _nested=True)}")
        return "\n".join(lines) if lines else "Not available"

    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, dict):
                # Render first field on the dash line, indent the rest to align
                entries = []
                for key, val in item.items():
                    if val is None or val == "" or val == [] or val == {}:
                        continue
                    entries.append(f"{_label(key)}: {_display(val, _nested=True)}")
                if not entries:
                    continue
                first, *rest = entries
                block = first + "".join(f"\n  {line}" for line in rest)
                lines.append(f"> {block}")
            else:
                rendered = _display(item, _nested=True)
                lines.append(f"> {rendered}")
        return "\n".join(lines) if lines else "Not available"

    if isinstance(value, bool):
        return "Yes" if value else "No"

    return str(value)

def _display_markup(value, _nested=False):
    """Render report values as safe ReportLab markup with bold field labels."""
    if value is None or value == "" or value == [] or value == {}:
        return "Not available"

    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(stripped)
            except (TypeError, ValueError):
                parsed = value
            if isinstance(parsed, (dict, list)):
                return _display_markup(parsed, _nested=_nested)
        # Some report sections already convert nested values to multiline
        # label/value text before they reach the table. Bold those labels too.
        plain_text = _display(value)
        rendered_lines = []
        for line in plain_text.splitlines():
            match = re.match(r"^(\\s*)([^:\\n]{1,60}:)(\\s*)(.*)$", line)
            if match:
                indent, label, spacing, remainder = match.groups()
                rendered_lines.append(
                    f"{escape(indent)}<b>{escape(label)}</b>{escape(spacing)}{escape(remainder)}"
                )
            else:
                rendered_lines.append(escape(line))
        return "<br/>".join(rendered_lines)

    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if _nested and (item is None or item == "" or item == [] or item == {}):
                continue
            lines.append(
                f"<b>{escape(_label(key))}</b> "
                f"{_display_markup(item, _nested=True)}"
            )
        return "<br/>".join(lines) if lines else "Not available"

    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, dict):
                rendered = _display_markup(item, _nested=True)
                if rendered != "Not available":
                    lines.append(f"&bull; {rendered}")
            else:
                rendered = _display_markup(item, _nested=True)
                if rendered != "Not available":
                    lines.append(f"&bull; {rendered}")
        return "<br/>".join(lines) if lines else "Not available"

    return escape(_display(value))


def _paragraph(value, style):
    return Paragraph(_display_markup(value).replace("\n", "<br/>"), style)


def _section_title(title, styles):
    return Paragraph(escape(title), styles["Section"])


def _table(rows, styles, widths=None):
    wrapped = []
    for row in rows:
        wrapped.append([
            Paragraph(_display_markup(cell).replace("\n", "<br/>"), styles["Cell"])
            for cell in row
        ])
    table = Table(wrapped, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243746")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F3F6F8"), colors.white]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D5DDE3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def _entity_rows(entities, entity_type):
    return sorted(
        [entity for entity in entities if entity.get("type") == entity_type],
        key=lambda entity: (entity.get("name") or "").casefold()
    )


def build_investigation_report(investigation):
    """Return a PDF byte stream for a JSON-compatible investigation mapping."""
    entities_map = investigation.get("entities") or {}
    relationships_map = investigation.get("relationships") or {}
    entities = list(entities_map.values()) if isinstance(entities_map, dict) else list(entities_map)
    relationships = list(relationships_map.values()) if isinstance(relationships_map, dict) else list(relationships_map)
    conflicts = investigation.get("conflicts") or []
    collector_runs = investigation.get("collector_runs") or []
    generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    regular_font, bold_font = _register_fonts()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle", parent=styles["Title"], fontName=bold_font,
        fontSize=25, leading=31, textColor=colors.HexColor("#183447"),
        alignment=TA_LEFT, spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        name="SubtitleCustom", parent=styles["Normal"], fontName=regular_font,
        fontSize=10, leading=15, textColor=colors.HexColor("#526574"), spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        name="Section", parent=styles["Heading2"], fontName=bold_font,
        fontSize=14, leading=18, textColor=colors.HexColor("#183447"),
        spaceBefore=13, spaceAfter=7, keepWithNext=True
    ))
    styles.add(ParagraphStyle(
        name="SubheadingCustom", parent=styles["Heading3"], fontName=bold_font,
        fontSize=10, leading=13, textColor=colors.HexColor("#294B60"),
        spaceBefore=5, spaceAfter=4, keepWithNext=True
    ))
    styles.add(ParagraphStyle(
        name="BodyCustom", parent=styles["BodyText"], fontName=regular_font,
        fontSize=8.5, leading=12, textColor=colors.HexColor("#253746"), spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        name="Cell", parent=styles["BodyText"], fontName=regular_font,
        fontSize=7.2, leading=9.5, wordWrap="CJK"
    ))
    styles.add(ParagraphStyle(
        name="SmallCustom", parent=styles["BodyText"], fontName=regular_font,
        fontSize=7, leading=9, textColor=colors.HexColor("#60717E")
    ))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=17*mm, leftMargin=17*mm,
        topMargin=18*mm, bottomMargin=18*mm,
        title=f"Corporate OSINT Investigation - {investigation.get('target', 'Unknown target')}",
        author="Corporate OSINT Tool"
    )

    def page_decor(canvas, document):
        canvas.saveState()
        width, height = A4
        canvas.setStrokeColor(colors.HexColor("#D5DDE3"))
        canvas.line(17*mm, 13*mm, width-17*mm, 13*mm)
        canvas.setFont(regular_font, 7)
        canvas.setFillColor(colors.HexColor("#60717E"))
        canvas.drawString(17*mm, 8.5*mm, "CORPORATE OSINT TOOL  /  INVESTIGATION REPORT")
        canvas.drawRightString(width-17*mm, 8.5*mm, f"Page {document.page}")
        canvas.restoreState()

    story = []
    story.append(Spacer(1, 17*mm))
    story.append(Paragraph("CORPORATE OSINT<br/>INVESTIGATION REPORT", styles["CoverTitle"]))
    story.append(Paragraph(escape(str(investigation.get("target") or "Unknown target")), styles["SubtitleCustom"]))
    story.append(Spacer(1, 5*mm))

    overview = [
        ["Investigation ID", investigation.get("id", "Not available")],
        ["Created", investigation.get("created_at", "Not available")],
        ["Report generated", generated_at],
        ["Status", investigation.get("status", "Unknown")],
        ["Entities", len(entities)],
        ["Relationships", len(relationships)],
        ["Preserved conflicts / warnings", len(conflicts)],
    ]
    story.append(_table([["Investigation overview", "Value"], *overview], styles, [62*mm, 113*mm]))
    story.append(Spacer(1, 5*mm))
    story.append(Paragraph(
        "This report summarizes information retained in the saved investigation. "
        "It does not independently verify source records or establish legal ownership "
        "where the collected evidence does not support that conclusion.",
        styles["BodyCustom"]
    ))

    story.append(_section_title("1. Organization profile", styles))
    organizations = _entity_rows(entities, "Organization")
    if organizations:
        for organization in organizations:
            story.append(Paragraph(escape(organization.get("name") or "Unnamed organization"), styles["SubheadingCustom"]))
            attributes = organization.get("attributes") or {}
            extensions = organization.get("extensions") or {}
            rows = [["Field", "Value"]]
            rows.extend([[key.replace("_", " "), _display(value)] for key, value in attributes.items()])
            if extensions:
                rows.extend([[f"Extension: {key.replace('_', ' ')}", _display(value)] for key, value in extensions.items()])
            story.append(_table(rows, styles, [48*mm, 127*mm]))
            story.append(Spacer(1, 3*mm))
    else:
        story.append(Paragraph("No organization entity was identified in this investigation.", styles["BodyCustom"]))

    story.append(_section_title("2. Associated persons", styles))
    people = _entity_rows(entities, "Person")
    if people:
        rows = [["Person", "Role / appointment information"]]
        for person in people:
            details = {}
            details.update(person.get("attributes") or {})
            details.update(person.get("extensions") or {})
            rows.append([person.get("name", "Unnamed person"), _display(details)])
        story.append(_table(rows, styles, [55*mm, 120*mm]))
    else:
        story.append(Paragraph("No person entities were collected.", styles["BodyCustom"]))

    story.append(_section_title("3. Associated organizations", styles))
    target_name = str(investigation.get("target") or "").casefold()
    target_organization = next(
        (item for item in organizations if str(item.get("name") or "").casefold() == target_name),
        None
    )
    if target_organization is None:
        target_organization = next((item for item in organizations if item.get("depth", 0) == 0), None)
    if target_organization is None and organizations:
        target_organization = organizations[0]
    related_orgs = [item for item in organizations if item is not target_organization]
    if len(related_orgs) > 0:
        story.append(_table(
            [["Organization", "Registration number", "Status"]] + [
                [item.get("name"), (item.get("attributes") or {}).get("registration_number"),
                 (item.get("attributes") or {}).get("status")]
                for item in related_orgs
            ], styles, [75*mm, 50*mm, 50*mm]
        ))
    else:
        story.append(Paragraph(
            "No additional organization entities were identified. The target organization, if present, is listed above.",
            styles["BodyCustom"]
        ))

    story.append(_section_title("4. Domain and network infrastructure", styles))
    domains = _entity_rows(entities, "Domain")
    ips = _entity_rows(entities, "IP")
    dns_records = _entity_rows(entities, "DNSRecord")
    for label, records, headers in [
        ("Domains", domains, ["Domain", "Depth", "Attributes"]),
        ("IP addresses", ips, ["IP address", "Depth", "Enrichment"]),
        ("DNS records", dns_records, ["DNS record", "Depth", "Attributes"]),
    ]:
        story.append(Paragraph(f"<b>{label}</b> ({len(records)})", styles["BodyCustom"]))
        if records:
            rows = [headers]
            for item in records:
                details = {}
                details.update(item.get("attributes") or {})
                details.update(item.get("extensions") or {})
                rows.append([item.get("name"), item.get("depth", 0), _display(details)])
            story.append(_table(rows, styles, [55*mm, 15*mm, 105*mm]))
        else:
            story.append(Paragraph(f"No {label.lower()} were collected.", styles["SmallCustom"]))
        story.append(Spacer(1, 2*mm))

    story.append(_section_title("5. Email security", styles))
    email_records = [
        item for item in dns_records
        if any(token in str(item.get("name", "")).upper() for token in ("SPF", "DMARC", "DKIM"))
        or any(token in json.dumps(item.get("attributes", {}), default=str).upper() for token in ("SPF", "DMARC", "DKIM"))
    ]
    if email_records:
        story.append(_table(
            [["Record", "Details"]] + [
                [item.get("name"), _display(item.get("attributes") or {})]
                for item in email_records
            ], styles, [55*mm, 120*mm]
        ))
    else:
        story.append(Paragraph("No SPF, DMARC or DKIM records were retained in the investigation.", styles["BodyCustom"]))

    story.append(_section_title("6. Relationships", styles))
    if relationships:
        entity_names = {item.get("id"): item.get("name") for item in entities}
        rows = [["Source", "Relationship", "Target", "Attributes"]]
        for relation in relationships:
            rows.append([
                entity_names.get(relation.get("source"), relation.get("source")),
                relation.get("type"),
                entity_names.get(relation.get("target"), relation.get("target")),
                _display(relation.get("attributes") or {})
            ])
        story.append(_table(rows, styles, [43*mm, 35*mm, 43*mm, 54*mm]))
    else:
        story.append(Paragraph("No relationships were recorded.", styles["BodyCustom"]))

    story.append(_section_title("7. Sources and evidence", styles))
    evidence_rows = [["Entity", "Source", "Method", "Collected at", "URL"]]
    evidence_count = 0
    for entity in entities:
        for evidence in entity.get("evidence") or []:
            evidence_count += 1
            evidence_rows.append([
                entity.get("name"), evidence.get("source"), evidence.get("method"),
                evidence.get("collected_at"), evidence.get("url")
            ])
    for relation in relationships:
        for evidence in relation.get("evidence") or []:
            evidence_count += 1
            evidence_rows.append([
                f"{relation.get('type')} relationship", evidence.get("source"),
                evidence.get("method"), evidence.get("collected_at"), evidence.get("url")
            ])
    if evidence_count:
        story.append(_table(evidence_rows, styles, [35*mm, 30*mm, 35*mm, 34*mm, 41*mm]))
    else:
        story.append(Paragraph("No evidence records were retained.", styles["BodyCustom"]))

    story.append(_section_title("8. Collection diagnostics", styles))
    if collector_runs:
        rows = [["Collector", "Target", "Status", "Entities", "Relationships", "Messages"]]
        for run in collector_runs:
            messages = [*(run.get("errors") or []), *(run.get("warnings") or [])]
            rows.append([
                run.get("collector"), run.get("entity_name") or run.get("entity_id"),
                run.get("status"), run.get("entities_discovered", 0),
                run.get("relationships_discovered", 0), _display(messages)
            ])
        story.append(_table(rows, styles, [31*mm, 33*mm, 19*mm, 17*mm, 20*mm, 55*mm]))
    else:
        story.append(Paragraph(
            "Collector-level diagnostics are not available in this saved investigation (for example, it may predate diagnostics recording).",
            styles["BodyCustom"]
        ))

    story.append(_section_title("9. Preserved conflicts and warnings", styles))
    if conflicts:
        rows = [["Type", "Entity / field", "Existing value", "Incoming value / message"]]
        for conflict in conflicts:
            rows.append([
                conflict.get("kind", "Conflict"),
                f"{conflict.get('entity_id', '')} {conflict.get('field', '')}".strip(),
                _display(conflict.get("existing_value")),
                _display(conflict.get("incoming_value") or conflict.get("message"))
            ])
        story.append(_table(rows, styles, [32*mm, 43*mm, 48*mm, 52*mm]))
    else:
        story.append(Paragraph("No conflicts or investigation warnings were recorded.", styles["BodyCustom"]))

    story.append(_section_title("10. Limitations and interpretation", styles))
    story.append(Paragraph(
        "Collected data reflects the coverage and availability of the external sources used during this investigation. "
        "An empty result does not necessarily prove that an attribute, record or relationship does not exist. "
        "Collector errors and warnings are listed above where diagnostics were available. "
        "Domain infrastructure associations, IP geolocation and hosting-provider identification may be approximate; "
        "they should not be interpreted as proof of legal ownership or physical location. "
        "Relationships should be interpreted together with their recorded evidence and collection method.",
        styles["BodyCustom"]
    ))

    doc.build(story, onFirstPage=page_decor, onLaterPages=page_decor)
    buffer.seek(0)
    return buffer.getvalue()


def save_investigation_report(investigation, output_directory="data/reports"):
    """Generate and persist a PDF report for a finalized investigation."""
    from dataclasses import asdict, is_dataclass

    if is_dataclass(investigation):
        data = asdict(investigation)
    elif isinstance(investigation, dict):
        data = investigation
    else:
        raise TypeError("Investigation must be a dataclass or dictionary")

    output_path = Path(output_directory)
    output_path.mkdir(parents=True, exist_ok=True)
    report_path = output_path / f"{data.get('id', 'investigation')}.pdf"
    report_path.write_bytes(build_investigation_report(data))
    return report_path
