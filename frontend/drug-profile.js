// Drug Intelligence Profile (BETA) — one comprehensive single-drug view.
// Combines: existing module snapshots (/overview), KOL/influence intelligence
// (/open-payments), live cross-module activity (/triggers) and the threat
// gauge (/battlecard). The "beta" deep-profile a team opens after seeing the
// Overview and clicking the KOL / Influence panel.
const API_BASE = "";
const drugInput = document.getElementById("drugInput");
const goBtn = document.getElementById("goBtn");
const statusEl = document.getElementById("status");
const content = document.getElementById("content");
const esc = (s) => UI.esc(s);

document.getElementById("dashDate").textContent =
  new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });

goBtn.addEventListener("click", load);
drugInput.addEventListener("keydown", (e) => e.key === "Enter" && load());

async function getJSON(url) {
  const res = await fetch(API_BASE + url);
  if (!res.ok) throw new Error(`${url} → ${res.status}`);
  return res.json();
}

const SCORE = { HIGH: 85, MEDIUM: 55, LOW: 25 };

function usd(n) {
  n = Number(n) || 0;
  if (n >= 1e6) return "$" + (n / 1e6).toFixed(1) + "M";
  if (n >= 1e3) return "$" + Math.round(n / 1e3) + "K";
  return "$" + Math.round(n);
}

function natLabel(n) {
  n = (n || "").trim();
  return (!n || n.toLowerCase() === "other") ? "General / Admin" : n;
}

const _MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function humanizeApproval(s) {
  s = String(s || "");
  s = s.replace(/SUPPL\s*AP/i, "Suppl. Approval").replace(/ORIG\s*AP/i, "Original Approval");
  s = s.replace(/\((\d{4})(\d{2})(\d{2})\)/, (m, y, mo) => `(${_MON[parseInt(mo, 10) - 1] || mo} ${y})`);
  return s;
}

// Parse {ST: count} of hiring roles from a hiring snapshot's raw jobs.
function hiringStateCounts(ov) {
  const counts = {};
  const jobs = (((ov.modules || {}).hiring || {}).snapshot || {}).raw_jobs || [];
  jobs.forEach((j) => {
    const m = /,\s*([A-Z]{2})\b/.exec(j.location || "");
    if (m) counts[m[1]] = (counts[m[1]] || 0) + 1;
  });
  return counts;
}

let _ov = null;  // keep the overview payload so the dual map can read hiring

function shortPayer(p) {
  if (!p) return "—";
  const base = p.replace(/\(.*?\)/g, "").trim();
  if (base.length <= 6) return base;
  const initials = base.split(/\s+/).map((w) => w[0]).join("").toUpperCase();
  return initials.length >= 2 ? initials : base;
}

async function load() {
  const drug = drugInput.value.trim() || "Ozempic";
  goBtn.disabled = true;
  statusEl.textContent = `Building intelligence profile for ${drug}…`;
  content.innerHTML = "";
  try {
    // Instant base (cached) data first.
    const ov = await getJSON(`/overview?drug=${encodeURIComponent(drug)}`);
    _ov = ov;
    renderShell(ov);
    statusEl.textContent = "";
    // Then enrich each section without blocking the page.
    loadInfluence(drug);
    loadActivity(drug);
    loadThreat(drug);
    loadTargets();
  } catch (e) {
    statusEl.textContent = `Error: ${e.message}. Is the backend running?`;
  } finally {
    goBtn.disabled = false;
  }
}

// ---- Section 3: existing module data ("old data") ------------------------
function moduleSummary(ov) {
  const m = ov.modules || {};
  const ma = m.market_access || {}, msg = m.messaging || {}, hir = m.hiring || {}, reg = m.regulatory || {};
  const drugQ = encodeURIComponent(ov.drug);
  const row = (k, v) => `<div class="kpi-row"><span>${esc(k)}</span><span class="kpi-v">${v}</span></div>`;
  return `
    <div class="prof-grid4">
      <div class="kpi-card">
        <div class="kpi-head">🏛️ Market Access</div>
        ${row("List Price", esc(ma.list_price || "—"))}
        ${row("Payer", `<span title="${esc(ma.payer || "")}">${esc(shortPayer(ma.payer))}</span>`)}
        ${row("Formulary", ma.tier ? UI.tierBadge(ma.tier) : '<span class="muted">—</span>')}
        <a class="drill-btn" href="index.html?drug=${drugQ}">Full Breakdown →</a>
      </div>
      <div class="kpi-card">
        <div class="kpi-head">💬 Messaging</div>
        ${row("Sentiment", esc((msg.sentiment || "—")).replace(/^\w/, (c) => c.toUpperCase()))}
        ${row("Drift", msg.drift_detected ? '<b style="color:#fca5a5">Detected</b>' : "Stable")}
        ${row("Confidence", msg.confidence ? Math.round(msg.confidence * 100) + "%" : "—")}
        <a class="drill-btn" href="messaging.html">Full Breakdown →</a>
      </div>
      <div class="kpi-card">
        <div class="kpi-head">📈 Field Expansion</div>
        ${row("Open Roles", esc(String((hir.snapshot || {}).total_roles ?? (hir.available ? "—" : 0))))}
        ${row("Hot Region", esc(hir.geographic_cluster || "—"))}
        ${row("Sales Hires", esc(String(hir.sales ?? "—")))}
        <a class="drill-btn" href="hiring.html?drug=${drugQ}">Full Breakdown →</a>
      </div>
      <div class="kpi-card">
        <div class="kpi-head">🧪 Regulatory</div>
        ${row("Label / Approval", esc(humanizeApproval(reg.approval_or_label_change || "—").slice(0, 30)))}
        ${row("Patent (LOE)", esc(String(reg.loss_of_exclusivity_year || "—")))}
        ${row("Trial", esc(reg.trial_id || "—"))}
        <a class="drill-btn" href="regulatory.html?drug=${drugQ}">Full Breakdown →</a>
      </div>
    </div>`;
}

function renderShell(ov) {
  const drugQ = encodeURIComponent(ov.drug);
  content.innerHTML = `
    <div class="dash-drughead">
      <h2>[ 💊 ${esc(ov.drug)} ] INTELLIGENCE PROFILE</h2>
      <span id="threatPill" class="threat-pill MEDIUM">Threat Level: scoring…</span>
    </div>
    <p class="prof-intro">Unified deep profile — existing competitive snapshots combined with
      public KOL / Open Payments influence data and live cross-module activity.
      <span class="beta-note">Beta — aggregated from cached module data; not medical or investment advice.</span></p>

    <div class="card score-strip">
      <div class="kpi-head">Commercial Threat Score</div>
      <div id="gaugeBox">${UI.speedoGauge(50, "MEDIUM", "SCORING")}</div>
    </div>

    <div class="card prof-section">
      <div class="card-head"><h2>⚡ Current Activity — Live Cross-Module Triggers</h2>
        <span class="sub">correlated signals firing now</span></div>
      <div class="card-body" id="activityBody"><div class="muted">Analyzing live signals…</div></div>
    </div>

    <div class="card prof-section influence-card">
      <div class="card-head"><h2>💰 KOL &amp; Influence Network</h2>
        <span class="sub">CMS Open Payments · Sunshine Act (public record)</span></div>
      <div class="card-body" id="influenceBody"><div class="muted">Pulling public payment records…</div></div>
    </div>

    <div class="card prof-section">
      <div class="card-head"><h2>🗺️ Combined Competitive Pressure Map</h2>
        <span class="sub">hiring activity + KOL spend, per state</span></div>
      <div class="card-body"><div id="dualMap" class="geomap">Loading map…</div></div>
    </div>

    <div class="card prof-section">
      <div class="card-head"><h2>🎯 KOL Target Finder <span class="prov tw">🔌 via TriggerWare</span></h2>
        <span class="sub">hot hiring region → US teaching hospitals</span></div>
      <div class="card-body" id="kolTargets"><div class="muted">Locating target institutions…</div></div>
    </div>

    <div class="card prof-section">
      <div class="card-head"><h2>📊 Existing Competitive Snapshots</h2>
        <span class="sub">market access · messaging · hiring · regulatory</span></div>
      <div class="card-body">${moduleSummary(ov)}</div>
    </div>

    <div class="card prof-section audit-card">
      <div class="card-head"><h2>Data Verification &amp; Sources</h2></div>
      <div class="card-body">${UI.sourcesLedger(ov.sources)}${UI.sourceLegend()}</div>
    </div>`;
  UI.wireCopyButtons(content);
}

// ---- Section 1: live activity (triggers) ---------------------------------
async function loadActivity(drug) {
  const el = document.getElementById("activityBody");
  try {
    const tr = await getJSON(`/triggers?drug=${encodeURIComponent(drug)}`);
    if (el) el.innerHTML = UI.aiBriefBanner(tr.ai_brief) + UI.triggerCards(tr.triggers);
  } catch (e) {
    if (el) el.innerHTML = `<div class="muted">Trigger analysis unavailable right now.</div>`;
  }
}

// ---- Section 2: full KOL / influence detail ------------------------------
function natureBars(breakdown) {
  const items = (breakdown || []).slice(0, 5);
  if (!items.length) return "";
  const max = Math.max(1, ...items.map((b) => b.amount));
  return `<div class="nat-bars">${items.map((b) => `
    <div class="nat-row">
      <span class="nat-label">${esc(natLabel(b.nature))}</span>
      <span class="nat-track"><span class="nat-fill" style="width:${Math.round((b.amount / max) * 100)}%"></span></span>
      <b class="nat-amt">${usd(b.amount)}</b>
      <span class="nat-n">${b.count} pmts</span>
    </div>`).join("")}</div>`;
}

function kolTable(kols) {
  if (!kols || !kols.length) return `<div class="muted">No KOL records.</div>`;
  return `<table class="matrix kol-table">
    <thead><tr><th>#</th><th>Physician (public record)</th><th>State</th><th>Specialty</th><th>Payment Type</th><th>Disclosed $</th></tr></thead>
    <tbody>${kols.map((k, i) => `<tr>
      <td>${i + 1}</td>
      <td class="mx-drug">${esc(k.name)}</td>
      <td>${esc(k.state || "—")}</td>
      <td>${esc(k.specialty || "—")}</td>
      <td>${esc(natLabel(k.top_nature) || "—")}</td>
      <td><b>${usd(k.amount)}</b> <span class="kol-n">${k.payments} pmts</span></td>
    </tr>`).join("")}</tbody>
  </table>
  <div class="mx-note">* Public Open Payments disclosures only — name, state, specialty, dollars and payment type. No personal, social or influence inferences.</div>`;
}

async function loadInfluence(drug) {
  const el = document.getElementById("influenceBody");
  if (!el) return;
  try {
    const op = await getJSON(`/open-payments?drug=${encodeURIComponent(drug)}`);
    if (!op || !op.total_amount) { el.innerHTML = `<div class="muted">No Open Payments data yet.</div>`; return; }
    const mode = op.data_mode === "live"
      ? `<span class="mode live">live</span>` : `<span class="mode mock">sample</span>`;
    const nStates = (op.by_state || []).length;
    const stateCounts = {};
    (op.by_state || []).forEach((s) => { if (s.state) stateCounts[s.state] = s.payments; });

    el.innerHTML = `
      <div class="inf-headline">
        <div class="inf-big">${usd(op.total_amount)}</div>
        <div class="inf-cap">disclosed speaker / consulting spend · ${esc(op.manufacturer || "")} · ${op.program_year} ${mode}
          <span class="prov gov" title="US government API — not scraped">🏛️ Gov API</span></div>
        <div class="inf-cap2">${op.total_payments || 0} payments · ${(op.top_kols || []).length} ranked KOLs · top state ${esc((op.by_state || [{}])[0].state || "—")} (of ${nStates})</div>
      </div>

      <div class="inf-split">
        <div class="inf-left">
          <div class="inf-sub">Where the money goes</div>
          ${natureBars(op.nature_breakdown)}
          <div class="inf-sub" style="margin-top:14px">Influence spend by state — payment count (of ${nStates} states)</div>
          <div id="kolMap" class="geomap">Loading map…</div>
        </div>
        <div class="inf-right">
          <div class="inf-sub">Top KOL network of ${(op.top_kols || []).length} — competitor's paid physicians</div>
          ${kolTable(op.top_kols)}
        </div>
      </div>`;
    UI.usGeoMap(document.getElementById("kolMap"), stateCounts, "payment");

    // Combined pressure map: hiring roles (from overview) + KOL $ by state.
    const kolDollars = {};
    (op.by_state || []).forEach((s) => { if (s.state) kolDollars[s.state] = s.amount; });
    UI.usDualMap(document.getElementById("dualMap"),
                 _ov ? hiringStateCounts(_ov) : {}, kolDollars);
  } catch (e) {
    el.innerHTML = `<div class="muted">Open Payments unavailable right now.</div>`;
  }
}

// ---- KOL Target Finder: hot hiring state -> teaching hospitals (TriggerWare)
async function loadTargets() {
  const el = document.getElementById("kolTargets");
  if (!el || !_ov) return;
  const counts = hiringStateCounts(_ov);
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
  if (!top) {
    el.innerHTML = `<div class="muted">No geo-tagged hiring yet — can't pick a target region.</div>`;
    return;
  }
  const state = top[0];
  el.innerHTML = `<div class="muted">Finding teaching hospitals in ${esc(state)} via TriggerWare…</div>`;
  try {
    const r = await getJSON(`/triggerware/hospitals?state=${encodeURIComponent(state)}`);
    const hs = r.hospitals || [];
    if (!hs.length) {
      el.innerHTML = `<div class="muted">TriggerWare returned no teaching hospitals for ${esc(state)}.</div>`;
      return;
    }
    el.innerHTML = `
      <div class="tw-note">Competitor is concentrating hiring in <b>${esc(state)}</b> (${top[1]} roles) —
        prioritize KOL / MSL coverage at these <b>${hs.length}</b> US teaching hospitals.</div>
      <div class="hosp-grid">${hs.map((h) =>
        `<div class="hosp"><b>${esc(h.name)}</b><span>${esc(h.city)}, ${esc(state)}</span></div>`).join("")}</div>
      <div class="tw-src">Source: ${esc(r.source || "TriggerWare")}</div>`;
  } catch (e) {
    el.innerHTML = `<div class="muted">TriggerWare lookup unavailable right now.</div>`;
  }
}

// ---- Threat gauge --------------------------------------------------------
async function loadThreat(drug) {
  const pill = document.getElementById("threatPill");
  const gauge = document.getElementById("gaugeBox");
  try {
    const bc = await getJSON(`/battlecard?drug=${encodeURIComponent(drug)}`);
    const level = bc.threat_level || "MEDIUM";
    const score = SCORE[level] ?? 55;
    const dot = level === "HIGH" ? " 🔴" : level === "MEDIUM" ? " 🟠" : " 🟢";
    if (pill) { pill.className = `threat-pill ${level}`; pill.textContent = `Threat Level: ${level}${dot}`; }
    if (gauge) gauge.innerHTML = UI.speedoGauge(score, level);
  } catch (e) {
    if (pill) pill.textContent = "Threat Level: —";
  }
}

// Auto-load from ?drug= so drill-down links land ready.
(function () {
  const q = new URLSearchParams(location.search).get("drug");
  if (q) drugInput.value = q;
  load();
})();
