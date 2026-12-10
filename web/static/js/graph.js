const DEFAULT_COLORS = {
    Organization: "#82aeca", Person: "#d7a66e", Domain: "#83b59a",
    IP: "#8fa6b8", DNSRecord: "#a99abc", Location: "#77b7b0",
    Document: "#b39b82", Product: "#c5b16d"
};
const NODE_SHAPES = {
    Organization: "round-rectangle", Person: "ellipse", Domain: "diamond",
    IP: "ellipse", DNSRecord: "rectangle", Location: "star",
    Document: "cut-rectangle", Product: "triangle"
};
let cy = null;

function isCertificateOnlyDomain(entity) {
    return entity.type === "Domain" && Number(entity.depth || 0) > 0
        && (entity.evidence || []).some(item => String(item.source || "").toLowerCase() === "crt.sh");
}
function isPrimaryIp(entity, relationships, entityMap) {
    const related = relationships.filter(rel => rel.source === entity.id || rel.target === entity.id);
    if (related.length >= 2) return true;
    return related.some(rel => {
        const other = entityMap[rel.source === entity.id ? rel.target : rel.source];
        return other && other.type === "Domain" && Number(other.depth || 0) <= 1;
    });
}
export function prepareGraphData(investigation, filters) {
    const allEntities = Object.values(investigation.entities || {});
    const allRelationships = Object.values(investigation.relationships || {});
    const entityMap = Object.fromEntries(allEntities.map(entity => [entity.id, entity]));
    const maxDepth = filters.maxDepth === "all" ? Infinity : Number(filters.maxDepth);
    const query = String(filters.search || "").trim().toLowerCase();
    const allowedTypes = new Set(filters.entityTypes || []);
    const visibleEntities = allEntities.filter(entity => {
        if (Number(entity.depth || 0) > maxDepth) return false;
        if (filters.entityTypes && !allowedTypes.has(entity.type)) return false;
        if (filters.hideCertificates && isCertificateOnlyDomain(entity)) return false;
        if (entity.type === "IP" && filters.ipMode === "hide") return false;
        if (entity.type === "IP" && filters.ipMode === "main" && !isPrimaryIp(entity, allRelationships, entityMap)) return false;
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

export function renderGraph(container, entities, relationships, colors = {}, onSelect = () => {}, mode = "relationships") {
    if (cy) { cy.destroy(); cy = null; }
    container.innerHTML = "";
    if (!entities.length) {
        container.innerHTML = '<div class="graph-placeholder"><span>No entities match the current filters.</span></div>';
        return null;
    }
    const palette = { ...DEFAULT_COLORS, ...colors };
    const textColor = getComputedStyle(document.documentElement).getPropertyValue("--text").trim() || "#e5ebef";
    const grouped = mode === "types";
    const roots = entities.filter(entity => Number(entity.depth || 0) === 0);
    const minDepth = Math.min(...entities.map(entity => Number(entity.depth || 0)));
    const rootEntities = roots.length ? roots : entities.filter(entity => Number(entity.depth || 0) === minDepth);
    const rootIds = new Set(rootEntities.map(entity => entity.id));
    const typeNames = [...new Set(entities.filter(entity => !rootIds.has(entity.id)).map(entity => entity.type))].sort();

    const nodeElements = entities.map(entity => ({ data: {
        id: entity.id, label: entity.name || entity.id, entityType: entity.type,
        depth: entity.depth || 0, color: palette[entity.type] || "#89949d",
        shape: NODE_SHAPES[entity.type] || "ellipse",
        size: entity.type === "Organization" ? 38 : entity.type === "IP" ? 15 : entity.type === "DNSRecord" ? 17 : Number(entity.depth || 0) === 0 ? 34 : 25
    }}));
    const realEdges = relationships.map(rel => ({ data: {
        id: rel.id, source: rel.source, target: rel.target, label: rel.type || ""
    }}));
    const typeNodes = grouped ? typeNames.map(type => ({ data: {
        id: "__type_branch__" + type, label: type.toUpperCase(), isTypeBranch: true,
        color: palette[type] || "#89949d", entityType: type
    }})) : [];
    const layoutEdges = [];
    if (grouped) {
        typeNames.forEach(type => {
            const typeId = "__type_branch__" + type;
            rootEntities.forEach(root => layoutEdges.push({ data: {
                id: "__layout_root_" + encodeURIComponent(root.id) + "_" + type,
                source: root.id, target: typeId
            }, classes: "layout-edge" }));
            entities.filter(entity => !rootIds.has(entity.id) && entity.type === type).forEach(entity => {
                layoutEdges.push({ data: {
                    id: "__layout_type_" + type + "_" + encodeURIComponent(entity.id),
                    source: typeId, target: entity.id
                }, classes: "layout-edge" });
            });
        });
    }

    cy = window.cytoscape({
        container, elements: [...nodeElements, ...typeNodes, ...realEdges, ...layoutEdges],
        minZoom: 0.035, maxZoom: 3, wheelSensitivity: 0.18,
        style: [
            { selector: "node", style: {
                "background-color": "data(color)", "background-opacity": 0.16,
                "border-color": "data(color)", "border-width": 1.4,
                "label": "data(label)", "color": textColor,
                "font-family": "Manrope, sans-serif", "font-size": 10, "font-weight": 600,
                "text-wrap": "wrap", "text-max-width": 125, "text-valign": "bottom", "text-margin-y": 7,
                "width": "data(size)", "height": "data(size)", "shape": "data(shape)"
            }},
            { selector: 'node[entityType = "IP"]', style: { "label": "", "border-width": 1, "background-opacity": 0.3 } },
            { selector: 'node[entityType = "DNSRecord"]', style: { "label": "", "border-width": 1, "background-opacity": 0.22 } },
            { selector: "node[isTypeBranch]", style: {
                "shape": "round-rectangle", "width": 112, "height": 34,
                "background-color": "data(color)", "background-opacity": 0.13,
                "border-color": "data(color)", "border-width": 1.2,
                "label": "data(label)", "font-size": 10, "font-weight": 800,
                "text-valign": "center", "text-halign": "center", "text-margin-y": 0
            }},
            { selector: ".layout-edge", style: { "display": "none" } },
            { selector: "edge", style: {
                "width": 1, "line-color": "#657482", "target-arrow-color": "#8293a0",
                "target-arrow-shape": "triangle", "curve-style": "bezier",
                "arrow-scale": 0.65, "opacity": 0.58
            }},
            { selector: "edge:selected", style: { "line-color": "#d0dbe2", "target-arrow-color": "#d0dbe2", "width": 2 } },
            { selector: "node:selected", style: { "border-width": 3, "background-opacity": 0.5 } }
        ]
    });

    if (grouped) {
        const layoutCollection = cy.nodes().union(cy.edges(".layout-edge"));
        layoutCollection.layout({
            name: "breadthfirst",
            roots: rootEntities.map(entity => "#" + CSS.escape(entity.id)).join(", "),
            directed: true, circle: false, grid: false, spacingFactor: 1.7,
            avoidOverlap: true, nodeDimensionsIncludeLabels: true, padding: 65,
            animate: "end", animationDuration: 450
        }).run();
        cy.edges(".layout-edge").remove();
    } else {
        cy.layout({
            name: "cose", animate: "end", animationDuration: 450,
            nodeRepulsion: 14500, idealEdgeLength: 165, edgeElasticity: 80,
            gravity: 0.12, numIter: 500, padding: 60
        }).run();
    }
    cy.on("tap", "node", event => {
        if (event.target.data("isTypeBranch")) return;
        onSelect(event.target.id());
    });
    cy.on("tap", event => { if (event.target === cy) onSelect(null); });
    return cy;
}
export function fitGraph() { if (cy) cy.fit(undefined, 60); }
export function zoomGraph(factor) {
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width()/2, y: cy.height()/2 } });
}
