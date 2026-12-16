import { prepareGraphData, renderGraph, fitGraph, zoomGraph } from "./graph.js?v=20261216-2";

const state = {
    investigations: [],
    current: null,
    themeConfig: null,
    selectedEntityId: null,
    graph: null,
    runningInvestigationId: null,
    pollingInvestigationId: null
};

const $ = id => document.getElementById(id);
const entityIcon = {
    Organization: "building-2", Person: "user-round", Domain: "globe",
    IP: "server", DNSRecord: "database", Location: "map-pin",
    Document: "file-text", Product: "package"
};
const fallbackColors = {
    Organization: "#82aeca", Person: "#d7a66e", Domain: "#83b59a",
    IP: "#8fa6b8", DNSRecord: "#a99abc", Location: "#77b7b0",
    Document: "#b39b82", Product: "#c5b16d"
};

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[char]);
}

function formatValue(value) {
    if (value === null || value === undefined || value === "") return "Not provided";
    if (typeof value === "string") {
        const trimmed = value.trim();
        if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
            try {
                const parsed = JSON.parse(trimmed);
                if (parsed && typeof parsed === "object") return formatValue(parsed);
            } catch (_) {
                // Preserve ordinary text that is not valid JSON.
            }
        }
        const match = trimmed.match(/^(\\d{4})-(\\d{2})-(\\d{2})(?:[ T](\\d{2}:\\d{2}:\\d{2}))?$/);
        if (match) {
            const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
            const formatted = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }).format(date);
            return formatted + (match[4] ? ", " + match[4] : "");
        }
        return value;
    }
    if (Array.isArray(value)) {
        return value.length ? value.map(item => "- " + formatValue(item)).join("\\n") : "Not provided";
    }
    if (typeof value === "object") {
        return Object.entries(value).map(([key, item]) =>
            key.replaceAll("_", " ").replace(/\\b\\w/g, char => char.toUpperCase()) + ": " + formatValue(item)
        ).join("\\n");
    }
    if (typeof value === "boolean") return value ? "Yes" : "No";
    return String(value);
}

function renderStructuredValue(value) {
    if (value === null || value === undefined || value === "") {
        return '<span class="value-empty">Not provided</span>';
    }
    // Some collectors or older saved investigations contain JSON encoded as a string.
    // Parse it only for display; the saved investigation remains unchanged.
    if (typeof value === "string") {
        const trimmed = value.trim();
        if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
            try {
                const parsed = JSON.parse(trimmed);
                if (parsed && typeof parsed === "object") return renderStructuredValue(parsed);
            } catch (_) {
                // Keep ordinary text unchanged when it only resembles JSON.
            }
        }
        const isoDate = trimmed.match(/^(\\d{4})-(\\d{2})-(\\d{2})(?:[ T](\\d{2}:\\d{2}:\\d{2}))?$/);
        if (isoDate) {
            const date = new Date(Date.UTC(Number(isoDate[1]), Number(isoDate[2]) - 1, Number(isoDate[3])));
            const formatted = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }).format(date);
            return '<span class="value-text">' + escapeHtml(formatted + (isoDate[4] ? ", " + isoDate[4] : "")) + '</span>';
        }
    }
    if (Array.isArray(value)) {
        if (!value.length) return '<span class="value-empty">Empty list</span>';
        if (value.every(item => item === null || ["string", "number", "boolean"].includes(typeof item))) {
            return '<div class="value-chips">' + value.map(item =>
                '<span class="value-chip">' + escapeHtml(item ?? "Not provided") + '</span>'
            ).join("") + '</div>';
        }
        return '<div class="value-object-list">' + value.map(item =>
            '<div class="value-object-card">' + renderStructuredValue(item) + '</div>'
        ).join("") + '</div>';
    }
    if (typeof value === "object") {
        const entries = Object.entries(value);
        if (!entries.length) return '<span class="value-empty">No details</span>';
        return '<dl class="value-properties">' + entries.map(([key, item]) =>
            '<div class="value-property"><dt>' + escapeHtml(key.replaceAll("_", " ")) +
            '</dt><dd>' + renderStructuredValue(item) + '</dd></div>'
        ).join("") + '</dl>';
    }
    return '<span class="value-text">' + escapeHtml(value) + '</span>';
}

function refreshIcons() {
    if (window.lucide) window.lucide.createIcons();
}

async function requestJson(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return response.json();
}

async function loadThemeConfig() {
    try {
        state.themeConfig = await requestJson("/api/theme");
        const savedTheme = localStorage.getItem("corporate-osint-theme");
        applyTheme(savedTheme || state.themeConfig.default_theme);
    } catch (error) {
        console.warn("Theme configuration could not be loaded:", error);
    }
}

function applyTheme(name) {
    const themes = state.themeConfig?.themes || {};
    const stylesheet = themes[name] || themes[state.themeConfig?.default_theme];
    if (stylesheet) $("theme-stylesheet").href = stylesheet;
    if (name) localStorage.setItem("corporate-osint-theme", name);
}

function cycleTheme() {
    const names = Object.keys(state.themeConfig?.themes || {});
    if (names.length < 2) return;
    const currentHref = $("theme-stylesheet").getAttribute("href");
    const currentIndex = names.findIndex(name => state.themeConfig.themes[name] === currentHref);
    applyTheme(names[(currentIndex + 1) % names.length]);
}

async function loadInvestigations() {
    $("investigation-list").innerHTML = '<div class="empty-note">Loading…</div>';
    try {
        state.investigations = await requestJson("/api/investigations");
        $("investigation-count").textContent = state.investigations.length;
        renderInvestigationList();
        if (state.current) {
            const stillExists = state.investigations.some(item => item.id === state.current.id);
            if (stillExists) await selectInvestigation(state.current.id);
            else state.current = null;
        }
        if (!state.current && state.investigations.length) await selectInvestigation(state.investigations[0].id);
        if (!state.investigations.length) showEmptyState();
    } catch (error) {
        $("investigation-list").innerHTML = '<div class="empty-note">Could not load saved investigations. Check that the local server is running.</div>';
        console.error(error);
    }
}

function renderInvestigationList() {
    const list = $("investigation-list");
    if (!state.investigations.length) {
        list.innerHTML = '<div class="empty-note">No saved investigations yet. Run the collection pipeline first.</div>';
        return;
    }
    list.innerHTML = state.investigations.map(item => `
        <button class="investigation-item ${state.current?.id === item.id ? "selected" : ""}" data-id="${escapeHtml(item.id)}" type="button">
            <strong>${escapeHtml(item.target)}</strong>
            <span>${escapeHtml((item.created_at || "").slice(0, 10))} · ${item.entity_count} ENTITIES</span>
        </button>
    `).join("");
    list.querySelectorAll("[data-id]").forEach(button => button.addEventListener("click", () => selectInvestigation(button.dataset.id)));
}

async function selectInvestigation(id) {
    try {
        const data = await requestJson(`/api/investigations/${encodeURIComponent(id)}`);
        state.current = data;
        state.selectedEntityId = null;
        renderInvestigationList();
        renderInvestigation();
        if (data.status === "running") pollInvestigation(id);
    } catch (error) {
        console.error(error);
        $("graph-subtitle").textContent = "Could not load this investigation.";
    }
}

function showEmptyState() {
    state.current = null;
    $("target-title").textContent = "No saved investigations";
    $("target-meta").textContent = "Use the New Investigation panel to start a collection.";
    $("entity-total").textContent = "—";
    $("relationship-total").textContent = "—";
    $("conflict-total").textContent = "—";
    $("download-report-button").disabled = true;
    $("graph-canvas").innerHTML = '<div class="graph-placeholder"><i data-lucide="folder-search"></i><span>No investigation files found in data/investigations.</span></div>';
    $("graph-subtitle").textContent = "Waiting for saved collection data.";
    $("entity-inspector").innerHTML = '<div class="inspector-empty"><i data-lucide="folder-search"></i><strong>Nothing to inspect</strong><span>Saved JSON investigations will appear in this workspace.</span></div>';
    $("investigation-status").innerHTML = '<span class="status-dot"></span> WAITING';
    $("conflicts-panel").hidden = true;
    $("collector-runs-panel").hidden = true;
    $("collector-runs-list").innerHTML = "";
    $("graph-legend").innerHTML = "";
    $("visible-count").textContent = "0 NODES · 0 EDGES";
    refreshIcons();
}

function renderInvestigation() {
    const investigation = state.current;
    const entities = Object.values(investigation.entities || {});
    const relationships = Object.values(investigation.relationships || {});
    $("breadcrumb-target").textContent = investigation.target || "Investigation";
    $("target-title").textContent = investigation.target || "Untitled investigation";
    $("target-meta").textContent = `Created ${investigation.created_at || "unknown"} · ID ${investigation.id}`;
    $("entity-total").textContent = entities.length.toLocaleString();
    $("relationship-total").textContent = relationships.length.toLocaleString();
    $("conflict-total").textContent = (investigation.conflicts || []).length.toLocaleString();
    $("investigation-status").innerHTML = `<span class="status-dot"></span> ${escapeHtml(String(investigation.status || "UNKNOWN").toUpperCase())}`;
    $("download-report-button").disabled = investigation.status === "running" || investigation.status === "created";
    updateProgress(investigation);
    updateGraphSubtitle();

    const maxDepth = Math.max(0, ...entities.map(entity => Number(entity.depth || 0)));
    $("depth-filter").innerHTML = '<option value="all">All</option>' + Array.from({ length: maxDepth + 1 }, (_, depth) => `<option value="${depth}">${depth}</option>`).join("");
    $("depth-filter").value = "all";
    renderTypeFilters(entities);
    $("entity-search").value = "";
    $("hide-certificates").checked = true;
    state.selectedEntityId = null;
    renderFilteredGraph();
    renderConflicts();
    renderCollectorRuns();
    renderInspector(null);
}

function renderTypeFilters(entities, selectedTypes = null) {
    const types = [...new Set(entities.map(entity => entity.type))].sort();
    $("type-filter-options").innerHTML = types.map(type => `
        <label><input type="checkbox" value="${escapeHtml(type)}" ${(selectedTypes === null ? type !== "DNSRecord" : selectedTypes.has(type)) ? "checked" : ""}><span>${escapeHtml(type)}</span></label>
    `).join("");
    $("type-filter-options").querySelectorAll("input").forEach(input =>
        input.addEventListener("change", renderFilteredGraph)
    );
}

function getFilters() {
    return {
        hideCertificates: $("hide-certificates").checked,
        ipMode: $("ip-filter").value,
        maxDepth: $("depth-filter").value,
        search: $("entity-search").value,
        entityTypes: [...$("type-filter-options").querySelectorAll("input:checked")].map(input => input.value)
    };
}

function updateGraphSubtitle(entities = Object.values(state.current?.entities || {}), relationships = Object.values(state.current?.relationships || {})) {
    $("graph-subtitle").textContent = `${entities.length.toLocaleString()} entities connected by ${relationships.length.toLocaleString()} relationships`;
}

function renderFilteredGraph() {
    if (!state.current) return;
    const filtered = prepareGraphData(state.current, getFilters());
    const colors = state.themeConfig?.entity_colors || fallbackColors;
    state.graph = renderGraph($("graph-canvas"), filtered.entities, filtered.relationships, colors, renderInspector);
    $("graph-subtitle").textContent = `${filtered.entities.length.toLocaleString()} entities connected by ${filtered.relationships.length.toLocaleString()} relationships`;
    $("visible-count").textContent = `${filtered.entities.length} NODES · ${filtered.relationships.length} EDGES`;
    renderLegend(filtered.entities);
    if (state.selectedEntityId && filtered.entities.some(entity => entity.id === state.selectedEntityId)) {
        renderInspector(state.selectedEntityId);
    } else {
        state.selectedEntityId = null;
        renderInspector(null);
    }
    refreshIcons();
}

function renderLegend(entities) {
    const types = [...new Set(entities.map(entity => entity.type))].sort();
    const colors = state.themeConfig?.entity_colors || fallbackColors;
    $("graph-legend").innerHTML = types.map(type => `
        <span class="legend-item"><span class="legend-dot" style="background:${colors[type] || "#89949d"}"></span>${escapeHtml(type)}</span>
    `).join("");
}

function renderInspector(entityId) {
    state.selectedEntityId = entityId;
    if (!entityId || !state.current) {
        $("entity-inspector").innerHTML = '<div class="inspector-empty"><i data-lucide="mouse-pointer-2"></i><strong>No entity selected</strong><span>Choose a node in the graph to inspect its properties and evidence.</span></div>';
        refreshIcons();
        return;
    }
    const entity = state.current.entities?.[entityId];
    if (!entity) return;
    const color = (state.themeConfig?.entity_colors || fallbackColors)[entity.type] || "#89949d";
    const icon = state.themeConfig?.icons?.[String(entity.type).toLowerCase()] || entityIcon[entity.type] || "circle";
    const isImageIcon = icon.startsWith("http://") || icon.startsWith("https://") || icon.startsWith("/static/");
    const iconMarkup = isImageIcon
        ? `<img class="entity-icon" src="${escapeHtml(icon)}" alt="">`
        : `<i data-lucide="${escapeHtml(icon)}"></i>`;
    const related = Object.values(state.current.relationships || {}).filter(rel => rel.source === entityId || rel.target === entityId);
    const attributes = entity.attributes || {};
    const extensions = entity.extensions || {};
    const evidence = entity.evidence || [];

    const rows = object => Object.entries(object).map(([key, value]) => `
        <div class="detail-row"><span class="detail-key">${escapeHtml(key.replaceAll("_", " "))}</span><div class="detail-value">${renderStructuredValue(value)}</div></div>
    `).join("");

    $("entity-inspector").innerHTML = `
        <div class="entity-type-label" style="color:${color}">${iconMarkup}${escapeHtml(entity.type)} · DEPTH ${Number(entity.depth || 0)}</div>
        <div class="entity-name">${escapeHtml(entity.name)}</div>
        <div class="entity-id">${escapeHtml(entity.id)}</div>
        <section class="detail-section"><div class="detail-section-title">ATTRIBUTES <span>${Object.keys(attributes).length}</span></div>${rows(attributes) || '<div class="empty-note">No attributes recorded.</div>'}</section>
        <section class="detail-section"><div class="detail-section-title">EXTENSIONS <span>${Object.keys(extensions).length}</span></div>${rows(extensions) || '<div class="empty-note">No extensions recorded.</div>'}</section>
        <section class="detail-section"><div class="detail-section-title">RELATIONSHIPS <span>${related.length}</span></div>
            ${related.map(rel => {
                const outgoing = rel.source === entityId;
                const other = state.current.entities?.[outgoing ? rel.target : rel.source];
                return `<div class="detail-row"><span class="detail-key">${outgoing ? "OUT" : "IN"} · ${escapeHtml(rel.type)}</span><span class="detail-value">${escapeHtml(other?.name || (outgoing ? rel.target : rel.source))}</span></div>`;
            }).join("") || '<div class="empty-note">No relationships recorded.</div>'}
        </section>
        <section class="detail-section"><div class="detail-section-title">EVIDENCE <span>${evidence.length}</span></div>
            ${evidence.map(item => `<div class="evidence-item"><div class="evidence-source">${escapeHtml(item.source || "Unknown source")}</div><div class="evidence-method">${escapeHtml(item.method || "Collection")}</div>${item.url ? `<a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">Open source ↗</a>` : ""}</div>`).join("") || '<div class="empty-note">No evidence records.</div>'}
        </section>`;
    refreshIcons();
}

function renderConflicts() {
    const conflicts = state.current?.conflicts || [];
    $("conflicts-panel").hidden = conflicts.length === 0;
    $("conflicts-count").textContent = conflicts.length;
    $("conflicts-list").innerHTML = conflicts.map(conflict => `
        <div class="conflict-item">
            <div class="conflict-title">${escapeHtml(conflict.field || conflict.kind || "Data conflict")} · ${escapeHtml(conflict.entity_id || "")}</div>
            <div class="conflict-values">
                <div class="conflict-value"><span>EXISTING VALUE</span>${escapeHtml(formatValue(conflict.existing_value))}</div>
                <div class="conflict-value"><span>INCOMING VALUE</span>${escapeHtml(formatValue(conflict.incoming_value))}</div>
            </div>
        </div>
    `).join("");
}

function renderCollectorRuns() {
    const runs = state.current?.collector_runs || [];
    $("collector-runs-panel").hidden = runs.length === 0;
    $("collector-runs-count").textContent = runs.length;
    $("collector-runs-list").innerHTML = [...runs].reverse().map(run => {
        const status = String(run.status || "unknown").toUpperCase();
        const details = [
            `${Number(run.entities_discovered || 0)} entities`,
            `${Number(run.relationships_discovered || 0)} relationships`
        ].join(" · ");
        const messages = [...(run.errors || []), ...(run.warnings || [])];
        return `
            <div class="conflict-item">
                <div class="conflict-title">${escapeHtml(status)} · ${escapeHtml(run.collector || "Collector")} · ${escapeHtml(run.entity_name || run.entity_id || "")}</div>
                <div class="conflict-values">
                    <div class="conflict-value"><span>RESULT</span>${escapeHtml(details)}</div>
                    <div class="conflict-value"><span>MESSAGES</span>${messages.length ? messages.map(escapeHtml).join("<br>") : "No warnings or errors."}</div>
                </div>
            </div>
        `;
    }).join("");
}

$("download-report-button").addEventListener("click", () => {
    if (!state.current?.id || ["running", "created"].includes(state.current.status)) return;
    window.location.href = `/api/investigations/${encodeURIComponent(state.current.id)}/report`;
});

$("refresh-button").addEventListener("click", loadInvestigations);
$("reload-button").addEventListener("click", loadInvestigations);
$("fit-button").addEventListener("click", fitGraph);
$("zoom-in-button").addEventListener("click", () => zoomGraph(1.2));
$("zoom-out-button").addEventListener("click", () => zoomGraph(0.82));
$("theme-button").addEventListener("click", cycleTheme);
$("cancel-investigation").addEventListener("click", cancelInvestigation);
$("hide-certificates").addEventListener("change", renderFilteredGraph);
$("ip-filter").addEventListener("change", renderFilteredGraph);
$("depth-filter").addEventListener("change", renderFilteredGraph);
$("entity-search").addEventListener("input", renderFilteredGraph);

let pendingCandidates = null;
let pendingPayload = null;

async function submitInvestigation(payload) {
    const status = $("launch-status");
    const button = $("investigation-form").querySelector("button[type=submit]");
    button.disabled = true;
    status.textContent = "Resolving target and starting collection…";
    try {
        const response = await fetch("/api/investigations", {
            method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Could not start investigation");
        if (result.status === "selection_required") {
            pendingCandidates = result.candidates;
            pendingPayload = payload;
            $("candidate-picker").hidden = false;
            $("candidate-picker").innerHTML = '<strong>Several organizations matched. Select the target:</strong>' +
                result.candidates.map((candidate,index) => `
                    <label class="candidate-option"><input type="checkbox" value="${index}">
                    <span><b>${escapeHtml(candidate.name)}</b><br>${escapeHtml(candidate.country)} · ${escapeHtml(candidate.registration_number)} · ${escapeHtml(candidate.status || "Status unavailable")}<br><small>${escapeHtml(candidate.address || "")}</small></span></label>
                `).join("") +
                '<button class="launch-button" id="confirm-candidates" type="button">CONTINUE WITH SELECTED</button>';
            $("confirm-candidates").addEventListener("click", async () => {
                const indexes = [...$("candidate-picker").querySelectorAll('input:checked')].map(input => Number(input.value));
                if (!indexes.length) { status.textContent = "Select at least one candidate."; return; }
                $("candidate-picker").hidden = true;
                await submitInvestigation({...pendingPayload, selected_candidates:indexes.map(index => pendingCandidates[index])});
            });
            status.textContent = result.warnings?.join(" · ") || "Choose one or more matching organizations.";
            button.disabled = false;
            return;
        }
        $("candidate-picker").hidden = true;
        status.textContent = result.warnings?.join(" · ") || "Collection started. The investigation will appear below.";
        await loadInvestigations();
        if (result.investigation_id) {
            state.runningInvestigationId = result.investigation_id;
            await selectInvestigation(result.investigation_id);
            pollInvestigation(result.investigation_id);
        }
    } catch (error) {
        status.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}

function updateProgress(investigation) {
    const active = investigation.status === "running";
    $("progress-panel").hidden = !active;
    if (!active) return;
    const progress = investigation.progress || {};
    const phaseLabels = {
        queued: "Queued", starting: "Preparing investigation", collecting: "Collecting data",
        correlating: "Linking results", finalizing: "Saving results"
    };
    $("progress-label").textContent = phaseLabels[progress.phase] || "Investigation in progress";
    const completed = progress.completed_collectors ?? 0;
    $("progress-detail").textContent = progress.current || "Waiting for collector";
    const entityCount = progress.entities ?? Object.keys(investigation.entities || {}).length;
    const relationshipCount = progress.relationships ?? Object.keys(investigation.relationships || {}).length;
    $("progress-counts").textContent = `${completed} COLLECTORS · ${entityCount.toLocaleString()} NODES · ${relationshipCount.toLocaleString()} EDGES`;
    $("cancel-investigation").disabled = !state.runningInvestigationId;
}

async function cancelInvestigation() {
    const id = state.runningInvestigationId;
    if (!id) return;
    const button = $("cancel-investigation");
    button.disabled = true;
    $("progress-detail").textContent = "Cancellation requested. Waiting for the current collector to finish…";
    try {
        const response = await fetch(`/api/investigations/${encodeURIComponent(id)}/cancel`, { method: "POST" });
        if (!response.ok) throw new Error(`Request failed (${response.status})`);
    } catch (error) {
        $("progress-detail").textContent = `Could not request cancellation: ${error.message}`;
        button.disabled = false;
    }
}

function renderLiveUpdate(data) {
    state.current = data;
    const liveEntities = Object.values(data.entities || {});
    const currentTypeInputs = [...$("type-filter-options").querySelectorAll("input")];
    const currentTypes = currentTypeInputs.map(input => input.value).sort();
    const liveTypes = [...new Set(liveEntities.map(entity => entity.type))].sort();
    if (currentTypes.join("|") !== liveTypes.join("|")) {
        const selectedTypes = currentTypeInputs.length
            ? new Set(currentTypeInputs.filter(input => input.checked).map(input => input.value))
            : null;
        if (selectedTypes) liveTypes.forEach(type => { if (!currentTypes.includes(type) && type !== "DNSRecord") selectedTypes.add(type); });
        renderTypeFilters(liveEntities, selectedTypes);
    }

    const maxDepth = Math.max(0, ...liveEntities.map(entity => Number(entity.depth || 0)));
    const existingDepth = $("depth-filter").value;
    if ($("depth-filter").options.length < maxDepth + 2) {
        $("depth-filter").innerHTML = '<option value="all">All</option>' +
            Array.from({ length: maxDepth + 1 }, (_, depth) => `<option value="${depth}">${depth}</option>`).join("");
        $("depth-filter").value = existingDepth || "all";
    }

    $("entity-total").textContent = Object.keys(data.entities || {}).length.toLocaleString();
    $("relationship-total").textContent = Object.keys(data.relationships || {}).length.toLocaleString();
    $("conflict-total").textContent = (data.conflicts || []).length.toLocaleString();
    $("investigation-status").innerHTML = `<span class="status-dot"></span> ${escapeHtml(String(data.status || "UNKNOWN").toUpperCase())}`;
    $("download-report-button").disabled = data.status === "running" || data.status === "created";
    $("graph-subtitle").textContent = `${Object.keys(data.entities || {}).length.toLocaleString()} entities connected by ${Object.keys(data.relationships || {}).length.toLocaleString()} relationships`;
    updateProgress(data);
    renderFilteredGraph();
    renderConflicts();
    renderCollectorRuns();
}

async function pollInvestigation(id) {
    if (state.pollingInvestigationId === id) return;
    state.pollingInvestigationId = id;
    state.runningInvestigationId = id;
    const poll = async () => {
        if (state.pollingInvestigationId !== id) return;
        try {
            const data = await requestJson(`/api/investigations/${encodeURIComponent(id)}`);
            renderLiveUpdate(data);
            if (data.status === "running") setTimeout(poll, 1200);
            else {
                state.runningInvestigationId = null;
                state.pollingInvestigationId = null;
                $("progress-panel").hidden = true;
                $("launch-status").textContent = data.status === "completed"
                    ? "Investigation completed and saved."
                    : data.status === "cancelled"
                        ? "Investigation stopped. Partial results were saved."
                        : "Investigation finished with errors. Inspect the saved result.";
                await loadInvestigations();
            }
        } catch (error) {
            $("launch-status").textContent = error.message;
            setTimeout(poll, 1800);
        }
    };
    setTimeout(poll, 800);
}

$("investigation-form").addEventListener("submit", event => {
    event.preventDefault();
    const payload = {
        organization_name: $("input-organization").value.trim() || null,
        registration_number: $("input-registration").value.trim() || null,
        domain: $("input-domain").value.trim() || null,
        country: $("input-country").value || null
    };
    if (!payload.organization_name && !payload.registration_number && !payload.domain) {
        $("launch-status").textContent = "Enter at least one identifier.";
        return;
    }
    submitInvestigation(payload);
});

loadThemeConfig().finally(() => loadInvestigations().then(refreshIcons));
