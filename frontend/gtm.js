// Shared script for the Hiring and Regulatory pages.
// Both call POST /gtm-brief, render the COMBINED brief banner on top, then the
// section relevant to the current page (set via <body data-section="...">).
const API_BASE = "";
const SECTION = document.body.dataset.section; // "hiring" | "regulatory"

const compInput = document.getElementById("compInput");
const prodInput = document.getElementById("prodInput");
const goBtn = document.getElementById("goBtn");
const statusEl = document.getElementById("status");
const cardArea = document.getElementById("cardArea");

// Drug -> manufacturer (so a drill-down link with only ?drug= can set the competitor).
const MANUFACTURER = {
  ozempic: "Novo Nordisk", wegovy: "Novo Nordisk", rybelsus: "Novo Nordisk", victoza: "Novo Nordisk",
  mounjaro: "Eli Lilly", zepbound: "Eli Lilly", trulicity: "Eli Lilly",
};

goBtn.addEventListener("click", run);
[compInput, prodInput].forEach((el) =>
  el.addEventListener("keydown", (e) => e.key === "Enter" && run())
);

// Drill-down from the dashboard: /hiring.html?drug=Ozempic auto-loads.
(function autoLoadFromQuery() {
  const drug = new URLSearchParams(location.search).get("drug");
  if (!drug) return;
  prodInput.value = drug;
  const mfr = MANUFACTURER[drug.toLowerCase()];
  if (mfr) compInput.value = mfr;
  run();
})();

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function threatClass(score) {
  if (score >= 70) return "HIGH";
  if (score >= 40) return "MEDIUM";
  return "LOW";
}

async function run() {
  const competitor = compInput.value.trim() || "Novo Nordisk";
  const product = prodInput.value.trim() || "Ozempic";
  goBtn.disabled = true;
  statusEl.textContent = `Analyzing ${SECTION} signals for ${competitor} / ${product}...`;
  cardArea.innerHTML = "";
  try {
    const res = await fetch(`${API_BASE}/gtm-brief`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ competitor, product, time_window: "Last 30 Days" }),
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    const d = await res.json();
    statusEl.textContent = "";
    render(d);
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}. Is the backend running?`;
  } finally {
    goBtn.disabled = false;
  }
}

function banner(d) {
  const score = d.combined_threat_score || 0;
  const cls = threatClass(score);
  return `
    <div class="brief-banner">
      <div class="banner-score ${cls}">
        <div class="score-num">${score}</div>
        <div class="score-lbl">${cls} THREAT</div>
        <div class="score-sub">Combined GTM (hiring + regulatory)</div>
      </div>
      <div class="banner-body">
        <div class="banner-title">${esc(d.competitor)} · ${esc(d.product)} <span class="muted">— ${esc(d.time_window)}</span></div>
        <div class="banner-summary">${esc(d.executive_summary || "")}</div>
        <div class="banner-meta">scored by ${esc(d.scored_by || "rule_based")}</div>
      </div>
    </div>`;
}

function hiringSection(d) {
  const h = d.hiring_signals;
  const rows = (h.roles || []).map((r) => `
    <tr>
      <td>${esc(r.job_title)}</td>
      <td>${esc(r.location)}</td>
      <td><span class="chip ${esc(r.function)}">${esc(r.function)}</span></td>
      <td>${esc(r.cluster)}</td>
      <td>${esc(r.posted_date)}</td>
    </tr>`).join("");

  return `
    <div class="card">
      <div class="card-head">
        <div><h2>Hiring / Expansion Signals</h2>
          <div class="sub">${esc(h.geographic_cluster)} · ${h.total_roles} roles · ${esc(h.data_mode)} data</div></div>
        <span class="sentiment ${threatClass(h.expansion_signal_score)}">SCORE ${h.expansion_signal_score}</span>
      </div>
      <div class="card-body">
        <div id="hiringMap" class="geomap"></div>
        <div class="brief"><span class="brief-label">Read</span> ${esc(h.strategic_interpretation)}
          <span class="muted"> (confidence ${Math.round((h.confidence||0)*100)}%)</span></div>
        <div class="metric-grid">
          <div class="metric"><div class="metric-num">${h.sales_roles_opened}</div><div class="metric-lbl">Sales</div></div>
          <div class="metric"><div class="metric-num">${h.medical_affairs_roles_opened}</div><div class="metric-lbl">Medical Affairs</div></div>
          <div class="metric"><div class="metric-num">${h.market_access_roles_opened || 0}</div><div class="metric-lbl">Market Access</div></div>
          <div class="metric"><div class="metric-num">${h.manufacturing_roles_opened}</div><div class="metric-lbl">Mfg / QA</div></div>
        </div>
        <h3>Open Roles</h3>
        <table class="data-table">
          <thead><tr><th>Title</th><th>Location</th><th>Function</th><th>Cluster</th><th>Posted</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>`;
}

const _MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function humanizeApproval(s) {
  s = String(s || "");
  s = s.replace(/SUPPL\s*AP/i, "Suppl. Approval").replace(/ORIG\s*AP/i, "Original Approval");
  s = s.replace(/\((\d{4})(\d{2})(\d{2})\)/, (m, y, mo) => `(${_MON[parseInt(mo, 10) - 1] || mo} ${y})`);
  return s;
}
// ClinicalTrials.gov leaves phase empty for observational/registry studies.
const phaseLabel = (p) => (!p || p === "N/A") ? "N/A (observational)" : p;

function regulatorySection(d) {
  const r = d.regulatory_signals;
  const rows = (r.trials || []).map((t) => `
    <tr>
      <td><a class="src-link" href="${esc(t.source_url)}" target="_blank" rel="noopener">${esc(t.trial_id)}</a></td>
      <td>${esc(phaseLabel(t.trial_phase))}</td>
      <td>${esc(t.trial_status)}</td>
      <td>${t.enrollment_count == null ? "—" : esc(t.enrollment_count)}</td>
      <td>${esc(t.indication || "")}</td>
    </tr>`).join("");

  const pe = r.patent_exclusivity || {};
  const facts = [
    ["Headline trial", r.trial_id],
    ["Phase", phaseLabel(r.trial_phase)],
    ["Status", r.trial_status],
    ["Enrollment", r.enrollment_count],
    ["Completion", r.completion_date],
    ["Approval / label change", humanizeApproval(r.approval_or_label_change)],
    ["Indication change", r.indication_change],
    ["Loss of exclusivity (est.)", pe.loss_of_exclusivity_year],
  ].filter(([, v]) => v != null && v !== "")
   .map(([k, v]) => `<div class="field"><span class="field-label">${esc(k)}</span><span class="field-val">${esc(v)}</span></div>`)
   .join("");

  const changes = (r.change_detection || {}).what_changed || [];
  const changeBlock = changes.length
    ? `<div class="block"><h3>Change Detection</h3><ul class="change-list">${changes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`
    : "";

  return `
    <div class="card">
      <div class="card-head">
        <div><h2>Regulatory / Clinical-Trial Signals</h2>
          <div class="sub">${esc(r.product)} · ${esc(r.data_mode)} data</div></div>
        <span class="sentiment ${threatClass(r.regulatory_impact_score)}">Reg. Signal: ${r.regulatory_impact_score}</span>
      </div>
      <div class="card-body">
        <div class="brief"><span class="brief-label">Read</span> ${esc(r.strategic_interpretation)}
          <span class="muted"> (confidence ${Math.round((r.confidence||0)*100)}%)</span></div>
        ${facts}
        ${pe.note && pe.loss_of_exclusivity_year ? `<div class="field"><span class="field-label"></span><span class="field-val muted">↳ ${esc(pe.note)}</span></div>` : ""}
        ${changeBlock}
        <h3>Trials (ClinicalTrials.gov)</h3>
        <table class="data-table">
          <thead><tr><th>NCT</th><th>Phase</th><th>Status</th><th>Enroll.</th><th>Indication</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>`;
}

function render(d) {
  const section = SECTION === "regulatory" ? regulatorySection(d) : hiringSection(d);
  cardArea.innerHTML = banner(d) + section;

  // Hiring drill-down shows the field-expansion map on top (same component as
  // the dashboard), shaded by the roles' state locations.
  if (SECTION === "hiring" && typeof UI !== "undefined" && UI.usGeoMap) {
    const counts = {};
    ((d.hiring_signals || {}).roles || []).forEach((r) => {
      const m = /,\s*([A-Z]{2})\b/.exec(r.location || "");
      if (m) counts[m[1]] = (counts[m[1]] || 0) + 1;
    });
    UI.usGeoMap(document.getElementById("hiringMap"), counts);
  }
}
