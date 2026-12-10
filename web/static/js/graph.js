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

export function renderGraph(container, entities, relationships, colors = {}, onSelect = () => {}, mode = "relationships", targetName = "") {
    if (cy) { cy.destroy(); cy = null; }
    container.innerHTML = "";
    if (!entities.length) {
        container.innerHTML = '<div class="graph-placeholder"><span>No entities match the current filters.</span></div>';
        return null;
    }

    const palette = { ...DEFAULT_COLORS, ...colors };
    const textColor = getComputedStyle(document.documentElement).getPropertyValue("--text").trim() || "#e5ebef";
    const grouped = mode === "types";
    const normalizeName = value => String(value || "").trim().toLowerCase().replace(/\\s+/g, " ");
    const wantedTarget = normalizeName(targetName);
    const exactTarget = entities.find(entity =>
        entity.type === "Organization" && normalizeName(entity.name) === wantedTarget
    );
    const depthZeroOrganizations = entities.filter(entity =>
        entity.type === "Organization" && Number(entity.depth || 0) === 0
    );
    const fallbackRoots = entities.filter(entity => Number(entity.depth || 0) === 0);
    const rootEntities = exactTarget
        ? [exactTarget]
        : depthZeroOrganizations.length
            ? [depthZeroOrganizations[0]]
            : fallbackRoots.length
                ? [fallbackRoots[0]]
                : [entities.reduce((best, entity) =>
                    Number(entity.depth || 0) < Number(best.depth || 0) ? entity : best
                , entities[0])];
    const rootIds = new Set(rootEntities.map(entity => entity.id));
    const groupedEntities = entities.filter(entity => !rootIds.has(entity.id));
    const typeNames = [...new Set(groupedEntities.map(entity => entity.type))].sort();
    const entitiesByType = Object.fromEntries(typeNames.map(type => [
        type,
        groupedEntities.filter(entity => entity.type === type)
            .sort((a, b) => String(a.name || a.id).localeCompare(String(b.name || b.id)))
    ]));

    // In type mode, assign explicit coordinates. A preset layout avoids the
    // unpredictable overlap and edge-driven positioning of force layouts.
    const positions = new Map();
    if (grouped) {
        const columnGap = 320;
        const centerOffset = (typeNames.length - 1) * columnGap / 2;
        const rootGap = 260;
        rootEntities.forEach((root, index) => {
            positions.set(root.id, {
                x: (index - (rootEntities.length - 1) / 2) * rootGap,
                y: -260
            });
        });
        typeNames.forEach((type, index) => {
            const x = index * columnGap - centerOffset;
            positions.set("__type_branch__" + type, { x, y: -90 });
            entitiesByType[type].forEach((entity, entityIndex) => {
                positions.set(entity.id, { x, y: 80 + entityIndex * 115 });
            });
        });
    }

    const nodeElements = entities.map(entity => ({
        data: {
            id: entity.id, label: entity.name || entity.id, entityType: entity.type,
            depth: entity.depth || 0, color: palette[entity.type] || "#89949d",
            shape: NODE_SHAPES[entity.type] || "ellipse",
            size: entity.type === "Organization" ? 40 : entity.type === "IP" ? 15 : entity.type === "DNSRecord" ? 17 : Number(entity.depth || 0) === 0 ? 36 : 27
        },
        ...(grouped ? { position: positions.get(entity.id) } : {})
    }));

    const typeNodes = grouped ? typeNames.map(type => ({
        data: {
            id: "__type_branch__" + type, label: type.toUpperCase(), isTypeBranch: true,
            color: palette[type] || "#89949d", entityType: type
        },
        position: positions.get("__type_branch__" + type)
    })) : [];

    const hierarchyEdges = [];
    if (grouped) {
        typeNames.forEach(type => {
            const typeId = "__type_branch__" + type;
            rootEntities.forEach(root => hierarchyEdges.push({
                data: {
                    id: "__hierarchy_root_" + encodeURIComponent(root.id) + "_" + type,
                    source: root.id, target: typeId
                },
                classes: "hierarchy-edge"
            }));
            entitiesByType[type].forEach(entity => hierarchyEdges.push({
                data: {
                    id: "__hierarchy_type_" + type + "_" + encodeURIComponent(entity.id),
                    source: typeId, target: entity.id
                },
                classes: "hierarchy-edge"
            }));
        });
    }

    // The type view intentionally excludes real relationships. They belong
    // in the connection view; drawing both sets creates the visual hairball.
    const realEdges = grouped ? [] : relationships.map(rel => ({
        data: { id: rel.id, source: rel.source, target: rel.target, label: rel.type || "" }
    }));

    cy = window.cytoscape({
        container,
        elements: [...nodeElements, ...typeNodes, ...realEdges, ...hierarchyEdges],
        minZoom: 0.025, maxZoom: 3, wheelSensitivity: 0.16,
        style: [
            { selector: "node", style: {
                "background-color": "data(color)", "background-opacity": 0.17,
                "border-color": "data(color)", "border-width": 1.5,
                "label": "data(label)", "color": textColor,
                "font-family": "Manrope, sans-serif", "font-size": 10, "font-weight": 600,
                "text-wrap": "wrap", "text-max-width": 180,
                "text-valign": "bottom", "text-halign": "center", "text-margin-y": 8,
                "width": "data(size)", "height": "data(size)", "shape": "data(shape)"
            }},
            { selector: 'node[entityType = "IP"]', style: { "label": "", "border-width": 1, "background-opacity": 0.3 } },
            { selector: 'node[entityType = "DNSRecord"]', style: { "label": "", "border-width": 1, "background-opacity": 0.22 } },
            { selector: "node[isTypeBranch]", style: {
                "shape": "round-rectangle", "width": 150, "height": 42,
                "background-color": "data(color)", "background-opacity": 0.15,
                "border-color": "data(color)", "border-width": 1.4,
                "label": "data(label)", "font-size": 10, "font-weight": 800,
                "text-valign": "center", "text-halign": "center", "text-margin-y": 0
            }},
            { selector: ".hierarchy-edge", style: {
                "width": 1.5, "line-color": "#748593", "target-arrow-color": "#748593",
                "target-arrow-shape": "triangle", "arrow-scale": 0.7,
                "curve-style": "straight", "opacity": 0.7
            }},
            { selector: "edge", style: {
                "width": 1, "line-color": "#657482", "target-arrow-color": "#8293a0",
                "target-arrow-shape": "triangle", "curve-style": "bezier",
                "arrow-scale": 0.6, "opacity": 0.42
            }},
            { selector: "edge:selected", style: { "line-color": "#d0dbe2", "target-arrow-color": "#d0dbe2", "width": 2 } },
            { selector: "node:selected", style: { "border-width": 3, "background-opacity": 0.5 } }
        ]
    });

    if (grouped) {
        cy.layout({ name: "preset", fit: true, padding: 95, animate: "end", animationDuration: 350 }).run();
    } else {
        cy.layout({
            name: "cose", animate: "end", animationDuration: 500,
            nodeRepulsion: 28000, idealEdgeLength: 210, edgeElasticity: 70,
            nodeOverlap: 45, componentSpacing: 180, gravity: 0.05,
            numIter: 1000, padding: 85, nodeDimensionsIncludeLabels: true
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
