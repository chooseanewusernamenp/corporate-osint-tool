const DEFAULT_COLORS = {
    Organization: "#82aeca", Person: "#d7a66e", Domain: "#83b59a",
    IP: "#8fa6b8", DNSRecord: "#a99abc", Location: "#77b7b0",
    Document: "#b39b82", Product: "#c5b16d"
};

const NODE_SHAPES = {
    Organization: "round-rectangle",
    Person: "ellipse",
    Domain: "diamond",
    IP: "ellipse",
    DNSRecord: "rectangle",
    Location: "star",
    Document: "cut-rectangle",
    Product: "triangle"
};

let cy = null;

function isCertificateOnlyDomain(entity) {
    return entity.type === "Domain" && Number(entity.depth || 0) > 0
        && (entity.evidence || []).some(item => String(item.source || "").toLowerCase() === "crt.sh");
}

export function prepareGraphData(investigation, filters) {
    const entities = Object.values(investigation.entities || {});
    const relationships = Object.values(investigation.relationships || {});
    const maxDepth = filters.maxDepth === "all" ? Infinity : Number(filters.maxDepth);
    const query = filters.search.trim().toLowerCase();
    const allowedTypes = new Set(filters.entityTypes || []);
    const visibleEntities = entities.filter(entity => {
        if (Number(entity.depth || 0) > maxDepth) return false;
        if (filters.entityTypes && !allowedTypes.has(entity.type)) return false;
        if (filters.hideCertificates && isCertificateOnlyDomain(entity)) return false;
        if (query && !String(entity.name || "").toLowerCase().includes(query)
            && !String(entity.id || "").toLowerCase().includes(query)) return false;
        return true;
    });
    const visibleIds = new Set(visibleEntities.map(entity => entity.id));
    const visibleRelationships = relationships.filter(rel =>
        visibleIds.has(rel.source) && visibleIds.has(rel.target)
        && !(filters.hideCertificates && rel.type === "CERTIFICATE_REVEALS")
    );
    return { entities: visibleEntities, relationships: visibleRelationships };
}

export function renderGraph(container, entities, relationships, colors = {}, onSelect = () => {}) {
    if (cy) { cy.destroy(); cy = null; }
    container.innerHTML = "";
    if (!entities.length) {
        container.innerHTML = '<div class="graph-placeholder"><span>No entities match the current filters.</span></div>';
        return null;
    }
    const palette = { ...DEFAULT_COLORS, ...colors };
    const textColor = getComputedStyle(document.documentElement).getPropertyValue("--text").trim() || "#e5ebef";
    const elements = [
        ...entities.map(entity => ({
            data: {
                id: entity.id, label: entity.name || entity.id, entityType: entity.type,
                depth: entity.depth || 0, color: palette[entity.type] || "#89949d",
                shape: NODE_SHAPES[entity.type] || "ellipse",
                size: entity.type === "Organization" ? 38
                    : entity.type === "IP" ? 15
                    : entity.type === "DNSRecord" ? 17
                    : Number(entity.depth || 0) === 0 ? 32 : 24
            }
        })),
        ...relationships.map(rel => ({ data: { id: rel.id, source: rel.source, target: rel.target, label: rel.type || "" } }))
    ];
    cy = window.cytoscape({
        container, elements, minZoom: 0.06, maxZoom: 3, wheelSensitivity: 0.18,
        style: [
            { selector: "node", style: {
                "background-color": "data(color)", "background-opacity": 0.16,
                "border-color": "data(color)", "border-width": 1.4,
                "label": "data(label)", "color": textColor,
                "font-family": "Manrope, sans-serif", "font-size": 10,
                "font-weight": 600, "text-wrap": "wrap", "text-max-width": 118,
                "text-valign": "bottom", "text-margin-y": 7,
                "width": "data(size)", "height": "data(size)", "shape": "data(shape)"
            }},
            { selector: 'node[entityType = "IP"]', style: {
                "label": "", "border-width": 1, "background-opacity": 0.3
            }},
            { selector: 'node[entityType = "DNSRecord"]', style: {
                "label": "", "border-width": 1, "background-opacity": 0.22
            }},
            { selector: "node:selected", style: { "border-width": 3, "background-opacity": 0.5 } },
            { selector: "edge", style: {
                "width": 1, "line-color": "#657482", "target-arrow-color": "#8293a0",
                "target-arrow-shape": "triangle", "curve-style": "bezier",
                "arrow-scale": 0.65, "opacity": 0.62
            }},
            { selector: "edge:selected", style: { "line-color": "#d0dbe2", "target-arrow-color": "#d0dbe2", "width": 2 } }
        ],
        layout: {
            name: "cose", animate: "end", animationDuration: 350,
            nodeRepulsion: 7800, idealEdgeLength: 115, edgeElasticity: 85,
            gravity: 0.2, numIter: 400, padding: 35
        }
    });
    cy.on("tap", "node", event => onSelect(event.target.id()));
    cy.on("tap", event => { if (event.target === cy) onSelect(null); });
    return cy;
}
export function fitGraph() { if (cy) cy.fit(undefined, 45); }
export function zoomGraph(factor) {
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width()/2, y: cy.height()/2 } });
}
