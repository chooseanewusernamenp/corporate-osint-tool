from dataclasses import asdict
from pathlib import Path

import streamlit as st

from storage.json_storage import JSONStorage
from visualization.graph import build_graph_html


DATA_DIRECTORY = Path("data/investigations")


st.set_page_config(
    page_title="Corporate OSINT Tool",
    page_icon="🕸️",
    layout="wide",
)

st.title("Corporate OSINT Tool")
st.caption("Interactive view of collected corporate intelligence")


def load_investigations():
    if not DATA_DIRECTORY.exists():
        return []

    storage = JSONStorage(str(DATA_DIRECTORY))
    investigations = []

    for file_path in sorted(
        DATA_DIRECTORY.glob("*.json"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):
        try:
            investigations.append(storage.load(file_path.stem))
        except (OSError, ValueError, KeyError, TypeError) as error:
            st.warning(f"Could not load {file_path.name}: {error}")

    return investigations


investigations = load_investigations()

if not investigations:
    st.info(
        "No saved investigations found. Run python main.py first to "
        "collect data and create a JSON investigation."
    )
    st.stop()


investigations_by_id = {
    investigation.id: investigation
    for investigation in investigations
}

selected_id = st.sidebar.selectbox(
    "Investigation",
    options=list(investigations_by_id),
    format_func=lambda item: (
        f"{investigations_by_id[item].target} "
        f"({investigations_by_id[item].created_at[:10]})"
    ),
)

investigation = investigations_by_id[selected_id]
all_entities = list(investigation.entities.values())
all_relationships = list(investigation.relationships.values())

st.sidebar.header("Graph filters")

entity_types = sorted({entity.type for entity in all_entities})
selected_entity_types = st.sidebar.multiselect(
    "Entity types",
    options=entity_types,
    default=entity_types,
)

relationship_types = sorted({
    relationship.type for relationship in all_relationships
})
selected_relationship_types = st.sidebar.multiselect(
    "Relationship types",
    options=relationship_types,
    default=relationship_types,
)

max_depth = max((entity.depth for entity in all_entities), default=0)
if max_depth > 0:
    selected_max_depth = st.sidebar.slider(
        "Maximum depth",
        min_value=0,
        max_value=max_depth,
        value=max_depth,
    )
else:
    selected_max_depth = 0
    st.sidebar.caption("Maximum depth: 0")

hide_certificates = st.sidebar.checkbox(
    "Hide Certificate Transparency results",
    value=True,
)

visible_entities = [
    entity for entity in all_entities
    if entity.type in selected_entity_types
    and entity.depth <= selected_max_depth
]

visible_entity_ids = {entity.id for entity in visible_entities}

visible_relationships = [
    relationship for relationship in all_relationships
    if relationship.type in selected_relationship_types
    and relationship.source in visible_entity_ids
    and relationship.target in visible_entity_ids
    and not (
        hide_certificates
        and relationship.type == "CERTIFICATE_REVEALS"
    )
]

connected_entity_ids = {
    endpoint
    for relationship in visible_relationships
    for endpoint in (relationship.source, relationship.target)
}

# When CT is hidden, omit certificate-only subdomains unless another
# visible relationship independently connects them to the investigation.
if hide_certificates:
    visible_entities = [
        entity for entity in visible_entities
        if not (
            entity.type == "Domain"
            and entity.depth > 0
            and any(
                item.source.lower() == "crt.sh"
                for item in entity.evidence
            )
            and entity.id not in connected_entity_ids
        )
    ]

visible_entity_ids = {entity.id for entity in visible_entities}
visible_relationships = [
    relationship for relationship in visible_relationships
    if relationship.source in visible_entity_ids
    and relationship.target in visible_entity_ids
]

metric_columns = st.columns(3)
metric_columns[0].metric("Entities", len(visible_entities))
metric_columns[1].metric("Relationships", len(visible_relationships))
metric_columns[2].metric("Preserved conflicts", len(investigation.conflicts))

st.subheader(investigation.target)
st.caption(
    f"Created: {investigation.created_at} · "
    f"Status: {investigation.status} · "
    f"Investigation ID: {investigation.id}"
)

if visible_entities:
    graph_html = build_graph_html(visible_entities, visible_relationships)
    st.components.v1.html(
        graph_html,
        height=740,
        scrolling=False,
    )
else:
    st.warning("No entities match the selected filters.")

st.divider()
st.subheader("Entity details")

if visible_entities:
    entity_by_id = {entity.id: entity for entity in visible_entities}
    selected_entity_id = st.selectbox(
        "Select an entity",
        options=list(entity_by_id),
        format_func=lambda item: (
            f"{entity_by_id[item].type}: {entity_by_id[item].name}"
        ),
    )
    selected_entity = entity_by_id[selected_entity_id]

    detail_tab, evidence_tab, links_tab = st.tabs(
        ["Attributes", "Evidence", "Relationships"]
    )

    with detail_tab:
        st.write("**Name**")
        st.write(selected_entity.name)
        st.write("**ID**")
        st.code(selected_entity.id)
        st.write("**Attributes**")
        st.json(selected_entity.attributes)
        st.write("**Extensions**")
        st.json(selected_entity.extensions)

    with evidence_tab:
        if selected_entity.evidence:
            st.dataframe(
                [asdict(item) for item in selected_entity.evidence],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No evidence records for this entity.")

    with links_tab:
        related = [
            relationship for relationship in all_relationships
            if relationship.source == selected_entity_id
            or relationship.target == selected_entity_id
        ]
        if related:
            rows = []
            for relationship in related:
                other_id = (
                    relationship.target
                    if relationship.source == selected_entity_id
                    else relationship.source
                )
                other = investigation.entities.get(other_id)
                rows.append({
                    "Direction": (
                        "Outgoing"
                        if relationship.source == selected_entity_id
                        else "Incoming"
                    ),
                    "Relationship": relationship.type,
                    "Related entity": (
                        f"{other.type}: {other.name}" if other else other_id
                    ),
                })
            st.dataframe(rows, use_container_width=True, hide_index=True)
        else:
            st.caption("No relationships for this entity.")

if investigation.conflicts:
    with st.expander(
        f"Data conflicts ({len(investigation.conflicts)})"
    ):
        st.dataframe(
            investigation.conflicts,
            use_container_width=True,
            hide_index=True,
        )
