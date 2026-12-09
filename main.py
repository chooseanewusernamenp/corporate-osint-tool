
from uuid import uuid4

from core.entity import Entity
from core.investigation import Investigation

from engine.pivoting import PivotingEngine
from engine.target_resolver import TargetResolver
from engine.domain_organization_correlator import DomainOrganizationCorrelator

from storage.json_storage import JSONStorage


# ==========================================
# 1. COLLECT USER INPUT
# ==========================================

print("========== CORPORATE OSINT INVESTIGATION ==========")
print("Enter at least one identifier.")
print("Country is optional. Currently supported: GB / NO.\n")

organization_name = input("Organization name (optional): ").strip()
registration_number = input("Registration number (optional): ").strip()
domain_name = input("Organization domain (optional): ").strip()
country = input("Country code (optional, GB / NO): ").strip().upper()

if not any((organization_name, registration_number, domain_name)):
    raise SystemExit("Error: At least one identifier is required.")

if country and country not in ("GB", "NO"):
    raise SystemExit("Error: Target resolution currently supports GB and NO.")


# ==========================================
# 2. NORMALIZE DOMAIN INPUT
# ==========================================

if domain_name:
    domain_name = domain_name.lower().strip()

    if domain_name.startswith("https://"):
        domain_name = domain_name[8:]
    elif domain_name.startswith("http://"):
        domain_name = domain_name[7:]

    domain_name = domain_name.split("/")[0].split(":")[0]


# ==========================================
# 3. RESOLVE ORGANIZATION
# ==========================================

candidates = []

if organization_name or registration_number:
    resolver = TargetResolver()

    print("\n========== TARGET RESOLUTION ==========")

    candidates, warnings = resolver.resolve(
        name=organization_name or None,
        registration_number=registration_number or None,
        country=country or None
    )

    for warning in warnings:
        print(f"[WARNING] {warning}")


# ==========================================
# 4. DISPLAY AND SELECT CANDIDATES
# ==========================================

selected_candidates = []

if candidates:

    print(f"\nFound {len(candidates)} candidate(s):\n")

    for index, candidate in enumerate(candidates, start=1):
        print(f"[{index}] {candidate['name']}")
        print(f"    Country: {candidate['country']}")
        print(f"    Registration number: {candidate['registration_number']}")
        print(f"    Status: {candidate['status']}")
        print(f"    Matched by: {', '.join(candidate['matched_by'])}")
        print(f"    Address: {candidate['address']}")
        print()

    if len(candidates) == 1:
        selected_candidates = candidates
        print("[+] Single candidate selected automatically.")

    else:
        print("Select candidate numbers separated by commas.")
        print("Example: 1 or 1,2")

        while True:
            selection = input("Selection: ").strip()

            try:
                indexes = [
                    int(item.strip()) - 1
                    for item in selection.split(",")
                ]

                if (
                    not indexes
                    or len(indexes) != len(set(indexes))
                    or any(
                        index < 0 or index >= len(candidates)
                        for index in indexes
                    )
                ):
                    raise ValueError

                selected_candidates = [
                    candidates[index]
                    for index in indexes
                ]

                break

            except ValueError:
                print("Invalid selection. Enter valid candidate numbers.")

elif organization_name or registration_number:
    print("\n[WARNING] No matching organization found.")

    if not domain_name:
        raise SystemExit(
            "Cannot start registry collection without a resolved organization. "
            "Try another name or registration number, or provide a domain."
        )

    print("[INFO] Continuing with domain-only investigation.")


# ==========================================
# 5. CREATE INVESTIGATION
# ==========================================

target_name = (
    selected_candidates[0]["name"]
    if selected_candidates
    else organization_name or domain_name
)

investigation = Investigation(
    id=f"investigation_{uuid4().hex[:12]}",
    target=target_name
)


# ==========================================
# 6. CREATE RESOLVED ORGANIZATION ENTITIES
# ==========================================

for candidate in selected_candidates:

    organization = Entity(
        id=(
            f"org:{candidate['country'].lower()}:"
            f"{candidate['registration_number']}"
        ),
        type="Organization",
        name=candidate["name"],
        attributes={
            "country": candidate["country"],
            "registration_number": candidate["registration_number"]
        },
        depth=0
    )

    investigation.add_entity(organization)


# ==========================================
# 7. CREATE DOMAIN ENTITY
# ==========================================

if domain_name:

    domain = Entity(
        id=f"domain:{domain_name}",
        type="Domain",
        name=domain_name,
        depth=0
    )

    investigation.add_entity(domain)


# ==========================================
# 8. RUN INVESTIGATION
# ==========================================

print("\n========== STARTING COLLECTION ==========")

investigation.status = "running"
engine = PivotingEngine()
investigation = engine.run(investigation)


# ==========================================
# 8.1 CORRELATE DOMAINS AND ORGANIZATIONS
# ==========================================

correlator = DomainOrganizationCorrelator()
new_relationships = correlator.run(investigation)

print(
    f"\n[+] Domain-organization relationships created: "
    f"{len(new_relationships)}"
)

# ==========================================
# 8.2 VALIDATE RELATIONSHIPS AND REPORT CONFLICTS
# ==========================================

relationship_issues = investigation.validate_relationships()

if relationship_issues:
    print("\\n[WARNING] Relationship validation found issues:")
    for issue in relationship_issues:
        print(f"  - {issue}")
else:
    print("[+] Relationship validation passed.")

if investigation.conflicts:
    print(
        f"[INFO] Preserved data conflicts: "
        f"{len(investigation.conflicts)}"
    )

# ==========================================
# 9. DISPLAY RESULTS
# ==========================================

print("\n=== ENTITY DEPTH DETAILS ===")

for entity in sorted(
    investigation.entities.values(),
    key=lambda e: (e.depth, e.type, e.name)
):
    print(
        f"[Depth {entity.depth}] "
        f"{entity.type}: {entity.name}"
    )


print("\n=== INVESTIGATION RESULTS ===")

print("Target:", investigation.target)
print("Entities:", len(investigation.entities))
print("Relationships:", len(investigation.relationships))


print("\n=== ORGANIZATION DETAILS ===")

for entity in investigation.entities.values():
    if entity.type == "Organization":
        print(f"\nName: {entity.name}")
        print(f"ID: {entity.id}")

        for key, value in entity.attributes.items():
            print(f"{key}: {value}")

        print("Extensions:", entity.extensions)


print("\n=== LOCATIONS ===")

for entity in investigation.entities.values():
    if entity.type == "Location":
        print(f"\n{entity.name}")
        print(entity.attributes)


print("\n=== PERSON DETAILS ===")

for entity in investigation.entities.values():
    if entity.type == "Person":
        print(f"\nName: {entity.name}")
        print(f"ID: {entity.id}")
        print(f"Attributes: {entity.attributes}")


print("\n=== RELATIONSHIP TYPES ===")

relationship_counts = {}

for relationship in investigation.relationships.values():
    relationship_counts[relationship.type] = (
        relationship_counts.get(relationship.type, 0) + 1
    )

for rel_type, count in sorted(relationship_counts.items()):
    print(f"{rel_type}: {count}")


# Detailed corporate role relationships are kept in the investigation data.
# The aggregate counts above are sufficient for console-level testing for now.
# Uncomment this block later when detailed relationship inspection is needed.
#
# print("\n=== CORPORATE ROLE RELATIONSHIPS ===")
#
# for relationship in investigation.relationships.values():
#     if relationship.type in (
#         "HAS_ROLE_HOLDER",
#         "HAS_CORPORATE_ROLE_HOLDER"
#     ):
#         print(
#             f"{relationship.source} -> {relationship.target}\n"
#             f"Type: {relationship.type}\n"
#             f"Attributes: {relationship.attributes}\n"
#             f"{'-' * 50}"
#         )


# ==========================================
# 10. SAVE INVESTIGATION
# ==========================================

investigation.status = "completed"

storage = JSONStorage()
storage.save(investigation)

print("\n[+] Investigation saved.")
