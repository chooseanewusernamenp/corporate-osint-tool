from html import escape

from pyvis.network import Network


ENTITY_COLORS = {
    "Organization": "#4C78A8",
    "Person": "#F2A541",
    "Domain": "#59A14F",
    "IP": "#E15759",
    "DNSRecord": "#B07AA1",
    "Location": "#76B7B2",
    "Document": "#9C755F",
    "Product": "#EDC948",
}

ENTITY_SHAPES = {
    "Organization": "dot",
    "Person": "ellipse",
    "Domain": "diamond",
    "IP": "box",
    "DNSRecord": "database",
    "Location": "star",
    "Document": "square",
    "Product": "triangle",
}


def _entity_tooltip(entity):
    lines = [
        f"<b>{escape(entity.name)}</b>",
        f"Type: {escape(entity.type)}",
        f"Depth: {entity.depth}",
    ]

    for section_name, values in (
        ("Attributes", entity.attributes),
        ("Extensions", entity.extensions),
    ):
        if values:
            lines.append(f"<br><b>{section_name}</b>")
            for key, value in values.items():
                lines.append(
                    f"<br>{escape(str(key))}: {escape(str(value))}"
                )

    if entity.evidence:
        lines.append("<br><b>Evidence</b>")
        for item in entity.evidence:
            source = escape(str(item.source))
            method = escape(str(item.method))
            lines.append(f"<br>{source}: {method}")
            if item.url:
                url = escape(str(item.url), quote=True)
                lines.append(f'<br><a href="{url}" target="_blank">Source</a>')

    return "".join(lines)


def build_graph_html(entities, relationships):
    """Build an interactive HTML graph from investigation objects."""
    network = Network(
        height="720px",
        width="100%",
        directed=True,
        bgcolor="#FFFFFF",
        font_color="#202124",
        cdn_resources="in_line",
    )

    for entity in entities:
        network.add_node(
            entity.id,
            label=entity.name,
            title=_entity_tooltip(entity),
            color=ENTITY_COLORS.get(entity.type, "#A0A0A0"),
            shape=ENTITY_SHAPES.get(entity.type, "dot"),
            size=24 if entity.depth == 0 else 18,
            borderWidth=2,
            font={"size": 14},
        )

    for relationship in relationships:
        network.add_edge(
            relationship.source,
            relationship.target,
            label=relationship.type,
            title=relationship.type,
            arrows="to",
            font={"size": 10, "align": "middle"},
            color={"color": "#9AA0A6", "highlight": "#202124"},
        )

    network.set_options(
        """
        {
          "interaction": {
            "hover": true,
            "navigationButtons": true,
            "keyboard": {"enabled": true},
            "multiselect": true
          },
          "physics": {
            "enabled": true,
            "solver": "barnesHut",
            "barnesHut": {
              "gravitationalConstant": -3500,
              "centralGravity": 0.25,
              "springLength": 150,
              "springConstant": 0.04,
              "damping": 0.12
            },
            "stabilization": {
              "enabled": true,
              "iterations": 250,
              "fit": true
            }
          },
          "edges": {
            "smooth": {"type": "dynamic"},
            "arrows": {"to": {"enabled": true, "scaleFactor": 0.7}}
          }
        }
        """
    )

    return network.generate_html(notebook=False)
