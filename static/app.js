/**
 * FlashDB KVDB Viewer - Frontend Logic
 */
(function () {
    "use strict";

    // ===== State =====
    let allData = null;       // Full API response
    let filteredSectors = []; // After applying filters

    // ===== DOM refs =====
    const $dbPath      = document.getElementById("dbPath");
    const $btnLoad     = document.getElementById("btnLoad");
    const $searchKey   = document.getElementById("searchKey");
    const $filterSector = document.getElementById("filterSector");
    const $filterKV    = document.getElementById("filterKV");
    const $btnExpandAll  = document.getElementById("btnExpandAll");
    const $btnCollapseAll = document.getElementById("btnCollapseAll");
    const $btnExport   = document.getElementById("btnExport");
    const $overview    = document.getElementById("overview");
    const $messageArea = document.getElementById("messageArea");
    const $sectorList  = document.getElementById("sectorList");

    // ===== Init =====
    function init() {
        // Bind events
        $btnLoad.addEventListener("click", loadData);
        $dbPath.addEventListener("keydown", function (e) {
            if (e.key === "Enter") loadData();
        });

        // Real-time filtering
        $searchKey.addEventListener("input", applyFilters);
        $filterSector.addEventListener("change", applyFilters);
        $filterKV.addEventListener("change", applyFilters);

        // Expand / Collapse
        $btnExpandAll.addEventListener("click", function () {
            document.querySelectorAll(".sector-card").forEach(function (el) {
                el.classList.add("open");
            });
        });
        $btnCollapseAll.addEventListener("click", function () {
            document.querySelectorAll(".sector-card").forEach(function (el) {
                el.classList.remove("open");
            });
        });

        // Export
        $btnExport.addEventListener("click", exportJSON);

        // Auto-load on start
        loadData();
    }

    // ===== Load data from API =====
    function loadData() {
        var path = $dbPath.value.trim() || "";
        showLoading();

        var url = "/api/sectors";
        if (path) url += "?path=" + encodeURIComponent(path);

        fetch(url)
            .then(function (res) {
                if (!res.ok) throw new Error("HTTP " + res.status);
                return res.json();
            })
            .then(function (data) {
                allData = data;
                if (data.errors && data.errors.length) {
                    console.warn("Parse errors:", data.errors);
                }
                renderOverview(data);
                applyFilters();
                hideMessage();
            })
            .catch(function (err) {
                showError("Failed to load data: " + err.message);
            });
    }

    // ===== Render overview stats =====
    function renderOverview(data) {
        document.getElementById("statSectors").textContent = data.sector_count;
        document.getElementById("statWithData").textContent = data.sectors_with_data;
        document.getElementById("statKVEntries").textContent = data.total_kv_entries;

        // Count unique keys
        var keys = {};
        data.sectors.forEach(function (s) {
            s.kv_entries.forEach(function (e) {
                keys[e.name] = true;
            });
        });
        document.getElementById("statKeys").textContent = Object.keys(keys).length;
    }

    // ===== Apply filters and render =====
    function applyFilters() {
        if (!allData) return;

        var keyword = $searchKey.value.trim().toLowerCase();
        var sectorFilter = $filterSector.value;
        var kvFilter = $filterKV.value;

        filteredSectors = allData.sectors.filter(function (sector) {
            // Sector status filter
            if (sectorFilter !== "ALL" && sector.store_status !== sectorFilter) {
                return false;
            }

            // Filter KV entries within sector
            var filteredEntries = sector.kv_entries.filter(function (entry) {
                // KV status filter
                if (kvFilter !== "ALL" && entry.status !== kvFilter) {
                    return false;
                }
                // Key name search
                if (keyword && entry.name.toLowerCase().indexOf(keyword) === -1) {
                    return false;
                }
                return true;
            });

            // If sector has no matching entries after filtering, hide it
            // (unless there's no keyword and no KV filter, then show all)
            if (keyword || kvFilter !== "ALL") {
                if (filteredEntries.length === 0) return false;
                // Attach filtered entries for rendering
                sector._filtered_entries = filteredEntries;
            } else {
                sector._filtered_entries = sector.kv_entries;
            }

            return true;
        });

        renderSectors(filteredSectors, keyword);
    }

    // ===== Render sector list =====
    function renderSectors(sectors, keyword) {
        if (!sectors.length) {
            $sectorList.innerHTML =
                '<div class="empty-state"><div class="icon">&#128194;</div>No matching sectors found.</div>';
            return;
        }

        var html = "";
        sectors.forEach(function (sector, idx) {
            var entries = sector._filtered_entries || sector.kv_entries;
            var isOpen = keyword ? " open" : "";

            html += '<div class="sector-card' + isOpen + '" data-idx="' + idx + '">';
            // Header
            html += '<div class="sector-header">';
            html += '  <div class="sector-title">';
            html += '    <span class="sector-chevron">&#9654;</span>';
            html += "    " + escapeHtml(sector.filename);
            html += "  </div>";
            html += '  <div class="sector-meta">';
            html += '    <span class="badge badge-' + badgeClass(sector.store_status) + '">' + sector.store_status + "</span>";
            html += '    <span class="badge badge-' + badgeClass(sector.dirty_status) + '">' + sector.dirty_status + "</span>";
            html += "    <span>" + entries.length + " entries</span>";
            html += "  </div>";
            html += "</div>";

            // Body
            html += '<div class="sector-body">';
            // Info line
            html += '<div class="sector-info">';
            html += "<span>Size: " + sector.file_size + " bytes</span>";
            if (sector.combined_next_sector !== null) {
                html += "<span>Next sector: " + sector.combined_next_sector + "</span>";
            }
            html += "</div>";

            // KV table
            if (entries.length) {
                html += '<div class="kv-table-wrap"><table class="kv-table">';
                html += "<thead><tr>";
                html += "<th>Key</th><th>Status</th><th>Value</th><th>Value (Hex)</th><th>Offset</th><th>Len</th>";
                html += "</tr></thead><tbody>";

                entries.forEach(function (entry) {
                    var nameHtml = keyword ? highlightMatch(entry.name, keyword) : escapeHtml(entry.name);
                    html += "<tr>";
                    html += '<td class="kv-name">' + nameHtml + "</td>";
                    html += '<td><span class="badge badge-' + badgeClass(entry.status) + '">' + entry.status + "</span></td>";
                    html += '<td class="kv-value">' + escapeHtml(entry.value) + "</td>";
                    html += '<td class="kv-hex">' + escapeHtml(entry.value_hex) + "</td>";
                    html += "<td>" + entry.offset + "</td>";
                    html += "<td>" + entry.value_len + "</td>";
                    html += "</tr>";
                });

                html += "</tbody></table></div>";
            } else {
                html += '<div class="sector-info">(no KV entries)</div>';
            }

            html += "</div>"; // sector-body
            html += "</div>"; // sector-card
        });

        $sectorList.innerHTML = html;

        // Bind toggle events
        document.querySelectorAll(".sector-header").forEach(function (el) {
            el.addEventListener("click", function () {
                this.parentElement.classList.toggle("open");
            });
        });
    }

    // ===== Export JSON =====
    function exportJSON() {
        var path = $dbPath.value.trim() || "";
        var url = "/api/export";
        if (path) url += "?path=" + encodeURIComponent(path);

        // Trigger download via hidden link
        var a = document.createElement("a");
        a.href = url;
        a.download = "flashdb_export.json";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    }

    // ===== Helpers =====
    function badgeClass(status) {
        var map = {
            WRITTEN: "written",
            DELETED: "deleted",
            USING: "using",
            FULL: "full",
            EMPTY: "empty",
            CLEAN: "clean",
            DIRTY: "dirty",
        };
        return map[status] || "empty";
    }

    function escapeHtml(str) {
        var div = document.createElement("div");
        div.appendChild(document.createTextNode(str));
        return div.innerHTML;
    }

    function highlightMatch(text, keyword) {
        var escaped = escapeHtml(text);
        var re = new RegExp("(" + escapeRegex(keyword) + ")", "gi");
        return escaped.replace(re, "<mark>$1</mark>");
    }

    function escapeRegex(str) {
        return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }

    function showLoading() {
        $messageArea.className = "message-area";
        $messageArea.innerHTML =
            '<div class="spinner"></div><br>Loading...';
        $sectorList.innerHTML = "";
    }

    function showError(msg) {
        $messageArea.className = "message-area error";
        $messageArea.textContent = msg;
        $sectorList.innerHTML = "";
    }

    function hideMessage() {
        $messageArea.className = "message-area";
        $messageArea.innerHTML = "";
    }

    // ===== Start =====
    document.addEventListener("DOMContentLoaded", init);
})();
