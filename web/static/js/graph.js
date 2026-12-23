const DEFAULT_COLORS = {
    Organization: "#ffffff", Person: "#e7806c", Domain: "#6dd09b",
    IP: "#6e98b9", DNSRecord: "#5d457b", Location: "#b8b96a",
    Document: "#b39b82", Product: "#c5b16d"
};
let cy = null;

function isCertificateOnlyDomain(entity) {
    return entity.type === "Domain" && Number(entity.depth || 0) > 0
        && (entity.evidence || []).some(item => String(item.source || "").toLowerCase() === "crt.sh");
}

export function prepareGraphData(investigation, filters) {
    const allEntities = Object.values(investigation.entities || {});
    const allRelationships = Object.values(investigation.relationships || {});
    const ipScores = allEntities.filter(entity => entity.type === "IP").map(entity => ({
        id: entity.id,
        score: allRelationships.filter(rel => rel.source === entity.id || rel.target === entity.id).length,
        depth: Number(entity.depth || 0),
        name: String(entity.name || entity.id)
    })).sort((a, b) => b.score - a.score || a.depth - b.depth || a.name.localeCompare(b.name));
    const mainIpIds = new Set(ipScores.slice(0, 12).map(item => item.id));
    const maxDepth = filters.maxDepth === "all" ? Infinity : Number(filters.maxDepth);
    const query = String(filters.search || "").trim().toLowerCase();
    const allowedTypes = new Set(filters.entityTypes || []);
    const visibleEntities = allEntities.filter(entity => {
        if (Number(entity.depth || 0) > maxDepth) return false;
        if (filters.entityTypes && !allowedTypes.has(entity.type)) return false;
        if (filters.hideCertificates && isCertificateOnlyDomain(entity)) return false;
        if (entity.type === "IP" && filters.ipMode === "hide") return false;
        if (entity.type === "IP" && filters.ipMode === "main" && !mainIpIds.has(entity.id)) return false;
        if (query && !String(entity.name || "").toLowerCase().includes(query)
            && !String(entity.id || "").toLowerCase().includes(query)) return false;
        return true;
    });
    const visibleIds = new Set(visibleEntities.map(entity => entity.id));
    const visibleRelationships = allRelationships.filter(rel =>
        visibleIds.has(rel.source) && visibleIds.has(rel.target)
        && !(filters.hideCertificates && rel.type === "CERTIFICATE_REVEALS")
    );
    return { entities: visibleEntities, relationships: visibleRelationships };
}

function makeIconData(type, color) {
    const icons = {
        Organization: "/static/icons/company.png",
        Person: "/static/icons/user-plus.svg",
        Domain: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
        IP: '<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M7 7h.01M7 17h.01M11 7h6M11 17h6"/>',
        DNSRecord: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="7" cy="6" r="1"/><circle cx="7" cy="12" r="1"/><circle cx="7" cy="18" r="1"/>',
        Location: '<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
        Document: '<path d="M6 3h8l5 5v13H6zM14 3v5h5M9 13h7M9 17h7"/>',
        Product: '<path d="m12 3 9 5-9 5-9-5 9-5ZM3 8v9l9 5 9-5V8M12 13v9"/>'
    };
    const icon = icons[type] || icons.Document;

    // Image paths are used directly; inline SVG paths are wrapped and encoded.
    if (icon.startsWith("/") || icon.startsWith("http://") || icon.startsWith("https://")) {
        return icon;
    }

    const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="' + color + '" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + icon + '</svg>';
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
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
    const degree = new Map(entities.map(entity => [entity.id, 0]));
    relationships.forEach(rel => {
        degree.set(rel.source, (degree.get(rel.source) || 0) + 1);
        degree.set(rel.target, (degree.get(rel.target) || 0) + 1);
    });
    const target = entities.find(entity => entity.type === "Organization" && Number(entity.depth || 0) === 0)
        || entities.find(entity => Number(entity.depth || 0) === 0)
        || entities[0];

    const nodeElements = entities.map(entity => {
        const color = palette[entity.type] || "#89949d";
        const isTarget = entity.id === target.id;
        const prominence = isTarget ? 50 : Math.min(42, 30 + Math.min(12, degree.get(entity.id) || 0));
        return {
            data: {
                id: entity.id, label: entity.name || entity.id, entityType: entity.type,
                color, icon: makeIconData(entity.type, color),
                size: prominence, isTarget
            }
        };
    });
    const edgeElements = relationships.map(rel => ({
        data: {
            id: rel.id,
            source: rel.source,
            target: rel.target,
            label: rel.type || "",
            externalInfrastructure: rel.attributes?.infrastructure_scope === "external_domain"
        }
    }));

    cy = window.cytoscape({
        container,
        elements: [...nodeElements, ...edgeElements],
        minZoom: 0.3, maxZoom: 4, wheelSensitivity: 0.16,
        style: [
            { selector: "node", style: {
                "width": "data(size)", "height": "data(size)",
                "shape": "ellipse", "background-color": "transparent",
                "background-opacity": 0, "background-image": "data(icon)",
                "background-fit": "none", "background-width": "75%", "background-height": "75%",
                "background-position-x": "50%", "background-position-y": "50%",
                "border-width": 1.1, "border-color": "data(color)",
                "label": "data(label)", "color": textColor,
                "font-family": "DotGothic16, monospace", "font-size": 11, "font-weight": 600,
                "text-wrap": "rectangle", "text-max-width": 125,
                "text-valign": "bottom", "text-halign": "center", "text-margin-y": 7,
                "text-background-color": "data(color)", "text-background-opacity": 0,
                "text-outline-width": 0
            }},
            { selector: "node[?isTarget]", style: {
                "width": 54, "height": 54, "border-width": 2.5,
                "background-color": "data(color)", "background-opacity": 0.1,
                "underlay-color": "data(color)", "underlay-opacity": 0.12, "underlay-padding": 7,
                "font-size": 11, "font-weight": 800, "text-max-width": 180
            }},
            { selector: 'node[entityType = "DNSRecord"]', style: {
                "width": 25, "height": 25, "border-width": 1, "opacity": 0.72,
                "text-opacity": 0
            }},
            { selector: 'node[entityType = "IP"]', style: {
                "width": 28, "height": 28, "border-width": 1.1
            }},
            { selector: "edge", style: {
                "width": 1.1, "line-color": "#82909b",
                "target-arrow-color": "#82909b", "target-arrow-shape": "triangle",
                "arrow-scale": 0.55, "curve-style": "bezier", "opacity": 0.42
            }},
            { selector: 'edge[?externalInfrastructure]', style: {
                "line-style": "dashed", "line-dash-pattern": [6, 4],
                "line-color": "#c49a6c", "target-arrow-color": "#c49a6c",
                "opacity": 0.78
            }},
            { selector: "edge:selected", style: {
                "line-color": "#d0dbe2", "target-arrow-color": "#d0dbe2",
                "width": 2.2, "opacity": 0.9
            }},
            { selector: "node:selected", style: {
                "border-width": 3, "border-color": "#f0f4f6",
                "underlay-opacity": 0.2, "underlay-padding": 9
            }}
        ]
    });

    cy.layout({
        name: "cose", animate: "end", animationDuration: 650,
        nodeRepulsion: 18000, idealEdgeLength: 145, edgeElasticity: 85,
        nodeOverlap: 35, componentSpacing: 150, gravity: 0.12,
        numIter: 1200, padding: 70, nodeDimensionsIncludeLabels: true,
        randomize: true
    }).run();

    cy.on("tap", "node", event => onSelect(event.target.id()));
    cy.on("tap", event => { if (event.target === cy) onSelect(null); });
    return cy;
}
export function fitGraph() { if (cy) cy.fit(undefined, 60); }
export function zoomGraph(factor) {
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width()/2, y: cy.height()/2 } });
}
