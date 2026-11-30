// ============================================================================
// WORKZONE - Admin Website JavaScript
// ============================================================================

document.addEventListener("DOMContentLoaded", function(){
    // Initialize any Chart.js charts rendered on the page
    initCharts();
});

// Tiny chart initialiser - reads data-* attributes
//
// Each canvas is initialised inside its own try/catch: a single malformed
// attribute used to throw out of forEach and silently kill EVERY chart on
// the page (that is exactly how the dashboard ended up chart-less).
// Per-slice palette so multi-segment charts (doughnut/pie) are readable -
// a single backgroundColor made every slice identical, so a 2-slice doughnut
// looked like a plain filled circle with no legend to explain it.
const WZ_PALETTE = ["#2878D9", "#16A36A", "#F59E0B", "#EF4444",
                    "#7C3AED", "#0EA5E9", "#DB2777", "#84CC16"];

function initCharts(){
    const canvases = document.querySelectorAll("[data-wz-chart]");
    if(!canvases.length) return;

    // Chart.js comes from a CDN - if it is blocked/offline the page must
    // say so instead of leaving empty boxes with no explanation.
    if(typeof Chart === "undefined"){
        console.error("Chart.js failed to load - charts cannot be rendered.");
        canvases.forEach(showChartLoadError);
        return;
    }

    canvases.forEach(canvas => {
        try {
            const type = canvas.dataset.wzChart;
            const labels = JSON.parse(canvas.dataset.wzLabels || "[]");
            const data = JSON.parse(canvas.dataset.wzData || "[]");
            const color = canvas.dataset.wzColor || "#2563eb";
            const segmented = type === "doughnut" || type === "pie";
            new Chart(canvas.getContext("2d"), {
                type: type,
                data: {
                    labels: labels,
                    datasets: [{
                        label: canvas.dataset.wzLabel || "Data",
                        data: data,
                        backgroundColor: segmented
                            ? data.map((_, i) => WZ_PALETTE[i % WZ_PALETTE.length])
                            : color,
                        borderColor: segmented ? "#ffffff" : color,
                        borderWidth: segmented ? 2 : 2,
                        tension: 0.3
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: segmented,
                            position: "bottom",
                            labels: { boxWidth: 12, font: { size: 11 }, padding: 12 }
                        }
                    }
                }
            });
        } catch(e){
            console.error("Could not initialise chart '" + (canvas.dataset.wzLabel || "?") + "':", e);
            showChartLoadError(canvas);
        }
    });
}

// Visible fallback so an empty box never looks like "charts are missing".
function showChartLoadError(canvas){
    if(!canvas.parentNode) return;
    const note = document.createElement("div");
    note.className = "canvas-placeholder mt-4";
    note.textContent = "Chart unavailable";
    canvas.parentNode.appendChild(note);
    canvas.style.display = "none";
}

// Confirm delete
function confirmAction(message, url){
    if(confirm(message)){
        window.location.href = url;
    }
}

// Permanently delete an employee (cascades to related records)
async function confirmDelete(url, name){
    // Build the message from separate pieces: the previous version put a
    // line-continuation backslash AFTER the closing quote, which left the
    // string unterminated and made the ENTIRE file a syntax error - so no
    // function in this file (charts included) ever ran.
    const msg = "PERMANENT DELETE\n\n" + name +
        "\n\nThis will permanently delete this employee and all related records " +
        "(documents, attendance, works, salary, reports).\n" +
        "This action CANNOT be undone.\n\nClick OK to confirm.";
    if(!confirm(msg)){
        return;
    }
    try {
        const res = await fetch(url, { method: "POST" });
        const json = await res.json();
        if(json.success){
            location.reload();
        } else {
            alert("Delete failed: " + (json.error || "unknown error"));
        }
    } catch(e){
        alert("Network error");
    }
}

// Toggle status via AJAX
async function toggleStatus(url){
    try {
        const res = await fetch(url, { method: "POST" });
        const json = await res.json();
        if(json.success){
            location.reload();
        } else {
            alert("Action failed: " + (json.error || "unknown error"));
        }
    } catch(e){
        alert("Network error");
    }
}

// Format currency
function formatINR(value){
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0 }).format(value || 0);
}

// Format datetime
function formatDateTime(iso){
    if(!iso) return "-";
    return new Date(iso).toLocaleString();
}
