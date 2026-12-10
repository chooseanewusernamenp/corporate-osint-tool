const DEFAULT_COLORS = {
    Organization: "#82aeca",
    Person: "#d7a66e",
    Domain: "#83b59a",
    IP: "#d17d78",
    DNSRecord: "#b59acb",
    Location: "#77b7b0",
    Document: "#b39b82",
    Product: "#c5b16d"
};

let cy = null;
let selectedNodeHandler = null;

function isCertificateOnlyDomain(entity) {
    return entity.type === "Domain"
        && Number(entity.depth || 0) > 0
        && (entity.evidence || []).some(item => String(item.source || "").toLowerCase() === "crt.sh");
}

export function prepareGraphData(investigation, filters) {
    const entities = Object.values(investigation.entities || {});
    const relationships = Object.values(investigation.relationships || {});
    const maxDepth = filters.maxDepth === "all" ? Infinity : Number(filters.maxDepth);
    const query = filters.search.trim().toLowerCase();

    let visibleEntities = entities.filter(entity => {
        if (Number(entity.depth || 0) > maxDepth) return false;
        if (filters.hideCertificates && isCertificateOnlyDomain(entity)) return false;
        if (query && !String(entity.name || "").toLowerCase().includes(query)
            && !String(entity.id || "").toLowerCase().includes(query)) return false;
        return true;
    });

    let visibleIds = new Set(visibleEntities.map(entity => entity.id));
    const visibleRelationships = relationships.filter(rel =>
        visibleIds.has(rel.source) && visibleIds.has(rel.target)
        && !(filters.hideCertificates && rel.type === "CERTIFICATE_REVEALS")
    );

    const usedIds = new Set();
    visibleRelationships.forEach(rel => { usedIds.add(rel.source); usedIds.add(rel.target); });
    if (query) visibleEntities = visibleEntities.filter(entity => usedIds.has(entity.id) || String(entity.name || "").toLowerCase().includes(query));
    visibleIds = new Set(visibleEntities.map(entity => entity.id));

    return {
        entities: visibleEntities,
        relationships: visibleRelationships.filter(rel => visibleIds.has(rel.source) && visibleIds.has(rel.target))
    };
}

export function renderGraph(container, entities, relationships, colors = {}, onSelect = () => {}) {
    if (cy) {
        cy.destroy();
        cy = null;
    }
    container.innerHTML = "";
    if (!entities.length) {
        container.innerHTML = '<div class="graph-placeholder"><span>No entities match the current filters.</span></div>';
        return null;
    }

    const palette = { ...DEFAULT_COLORS, ...colors };
    const elements = [
        ...entities.map(entity => ({
            data: {
                id: entity.id,
                label: entity.name || entity.id,
                entityType: entity.type,
                depth: entity.depth || 0,
                color: palette[entity.type] || "#89949d"
            }
        })),
        ...relationships.map(rel => ({
            data: {
                id: rel.id,
                source: rel.source,
                target: rel.target,
                label: rel.type || ""
            }
        }))
    ];

    cy = window.cytoscape({
        container,
        elements,
        minZoom: 0.08,
        maxZoom: 3,
        wheelSensitivity: 0.18,
        style: [
            {
                selector: "node",
                style: {
                    "background-color": "data(color)",
                    "background-opacity": 0.18,
                    "border-color": "data(color)",
                    "border-width": 1.5,
                    "label": "data(label)",
                    "color": "var(--text)",
                    "font-family": "Manrope, sans-serif",
                    "font-size": 10,
                    "font-weight": 600,
                    "text-wrap": "wrap",
                    "text-max-width": 118,
                    "text-valign": "bottom",
                    "text-margin-y": 8,
                    "width": ele => ele.data("depth") === 0 ? 34 : 26,
                    "height": ele => ele.data("depth") === 0 ? 34 : 26,
                    "shape": ele => {
                        const shapes = { Organization: "round-rectangle", Person: "ellipse", Domain: "diamond", IP: "hexagon", DNSRecord: "rectangle", Location: "star", Document: "cut-rectangle", Product: "triangle" };
                        return shapes[ele.data("entityType")] || "ellipse";
                    }
                }
            },
            { selector: "node:selected", style: { "border-width": 3, "background-opacity": 0.45, "overlay-opacity": 0.08, "overlay-color": "data(color)" } },
            { selector: "edge", style: { "width": 1, "line-color": "#657482", "target-arrow-color": "#8293a0", "target-arrow-shape": "triangle", "curve-style": "bezier", "arrow-scale": 0.7, "opacity": 0.72 } },
            { selector: "edge:selected", style: { "line-color": "#d0dbe2", "target-arrow-color": "#d0dbe2", "width": 2 } },
            { selector: ".dimmed", style: { "opacity": 0.12 } },
            { selector: ".search-hit", style: { "border-width": 4, "border-color": "#f0c77a", "background-opacity": 0.5 } }
        ],
        layout: {
            name: "cose",
            animate: "end",
            animationDuration: 450,
            nodeRepulsion: 6500,
            idealEdgeLength: 105,
            edgeElasticity: 90,
            gravity: 0.22,
            numIter: 650,
            padding: 35
        }
    });

    cy.on("tap", "node", event => onSelect(event.target.id()));
    cy.on("tap", event => {
        if (event.target === cy) onSelect(null);
    });
    return cy;
}

export function fitGraph() { if (cy) cy.fit(undefined, 45); }
export function zoomGraph(factor) { if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } }); }
export function focusNode(id) {
    if (!cy || !id) return;
    const node = cy.getElementById(id);
    if (!node.length) return;
    cy.elements().addClass("dimmed");
    node.removeClass("dimmed").addClass("search-hit");
    node.neighborhood().removeClass("dimmed");
    cy.animate({ center: { eles: node }, zoom: Math.max(cy.zoom(), 1) }, { duration: 250 });
}
export function clearFocus() { if (cy) cy.elements().removeClass("dimmed search-hit"); }
