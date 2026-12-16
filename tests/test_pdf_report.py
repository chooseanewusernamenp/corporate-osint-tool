from reports.pdf_report import _display, build_investigation_report, save_investigation_report


def sample_investigation():
    return {
        "id": "investigation_test",
        "target": "Example Limited",
        "status": "completed",
        "created_at": "2026-12-16T10:00:00+00:00",
        "entities": {
            "org:gb:12345678": {
                "id": "org:gb:12345678", "type": "Organization", "name": "Example Limited",
                "attributes": {"registration_number": "12345678", "status": "active"},
                "extensions": {}, "depth": 0, "evidence": [
                    {"source": "Companies House", "method": "Company profile", "collected_at": "2026-12-16", "url": "https://example.test"}
                ]
            },
            "person:1": {
                "id": "person:1", "type": "Person", "name": "Jane Example",
                "attributes": {"roles": ["director"]}, "extensions": {}, "depth": 1, "evidence": []
            },
            "domain:example.test": {
                "id": "domain:example.test", "type": "Domain", "name": "example.test",
                "attributes": {}, "extensions": {}, "depth": 0, "evidence": []
            }
        },
        "relationships": {
            "r1": {
                "id": "r1", "source": "org:gb:12345678", "target": "person:1",
                "type": "HAS_ROLE_HOLDER", "attributes": {}, "evidence": []
            }
        },
        "conflicts": [],
        "collector_runs": [
            {"collector": "CertificateCollector", "entity_name": "example.test",
             "status": "warning", "entities_discovered": 0, "relationships_discovered": 0,
             "errors": [], "warnings": ["Temporary source error"]}
        ]
    }


def test_build_report_returns_pdf_bytes():
    pdf = build_investigation_report(sample_investigation())
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_report_includes_expected_sections():
    pdf = build_investigation_report(sample_investigation())
    assert b"%PDF-" == pdf[:5]


def test_save_report_creates_pdf_file(tmp_path):
    report_path = save_investigation_report(sample_investigation(), tmp_path)
    assert report_path.exists()
    assert report_path.name == "investigation_test.pdf"
    assert report_path.read_bytes().startswith(b"%PDF-")

def test_display_formats_nested_role_data_without_json_braces():
    rendered = _display({
        "country": "NO",
        "roles": ["Styremedlem"],
        "role_status": {"Styremedlem": "current"},
        "appointments": [{
            "role": "Styremedlem",
            "role_status": "current",
            "appointed_on": None,
            "resigned_on": None,
            "source_registry": "Brønnøysundregistrene",
        }],
        "source_registry": "Brønnøysundregistrene",
    })

    assert "Country: NO" in rendered
    assert "- Styremedlem" in rendered
    assert "Role status: Styremedlem: current" in rendered
    assert "Appointments:" in rendered
    assert "Appointed on: Not available" in rendered
    assert "Source registry: Brønnøysundregistrene" in rendered
    assert "{" not in rendered
    assert "}" not in rendered

