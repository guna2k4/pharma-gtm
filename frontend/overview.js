// Exec dashboard: unifies /overview + /watchlist + /battlecard into one screen.
// Matches the verified-GTM mockup. Static-first (no drill-down clicks yet).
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

async function load() {
  const drug = drugInput.value.trim() || "Ozempic";
  goBtn.disabled = true;
  statusEl.textContent = `Loading dashboard for ${drug}…`;
  content.innerHTML = "";
  try {
    // Instant data first; battlecard (LLM) resolved separately so the page
    // never blocks on it.
    const [ov, wl] = await Promise.all([
      getJSON(`/overview?drug=${encodeURIComponent(drug)}`),
      getJSON(`/watchlist`).catch(() => ({ drugs: [] })),
    ]);
    render(ov, wl);            // render instantly from cached data
    statusEl.textContent = "";
    loadBattlecard(drug);      // threat gauge + playbook (LLM, non-blocking)
    loadIntel(drug);           // Open Payments + triggers (non-blocking)
  } catch (e) {
    statusEl.textContent = `Error: ${e.message}. Is the backend running?`;
  } finally {
    goBtn.disabled = false;
  }
}

const SCORE = { HIGH: 85, MEDIUM: 55, LOW: 25 };
const RX = { "prior authorization": "PA", "quantity limit": "QL", "step therapy": "ST" };

function stateCounts(snap) {
  const counts = {};
  ((snap || {}).raw_jobs || []).forEach((j) => {
    const m = /,\s*([A-Z]{2})\b/.exec(j.location || "");
    if (m) counts[m[1]] = (counts[m[1]] || 0) + 1;
  });
  return counts;
}

function regionSummary(snap) {
  snap = snap || {};
  const dom = (snap.signals || {}).geographic_cluster;
  if (!dom || dom === "Unknown") return "";
  const f = {};
  (snap.raw_jobs || []).forEach((j) => {
    if (j.cluster === dom) f[j.function] = (f[j.function] || 0) + 1;
  });
  const parts = [];
  if (f.manufacturing || f.quality) parts.push(`${(f.manufacturing || 0) + (f.quality || 0)} Manufacturing`);
  if (f.sales) parts.push(`${f.sales} Sales`);
  if (f.medical_affairs) parts.push(`${f.medical_affairs} Medical Affairs`);
  if (f.market_access) parts.push(`${f.market_access} Market Access`);
  return `[ Selected Region: ${esc(dom)} ] → ${parts.join(" | ") || "—"}`;
}

function rxCodes(arr) {
  return (arr || []).map((r) => RX[String(r).toLowerCase()] || String(r).slice(0, 2).toUpperCase());
}

function shortPayer(p) {
  if (!p) return "—";
  const base = p.replace(/\(.*?\)/g, "").trim();
  if (base.length <= 6) return base;
  const initials = base.split(/\s+/).map((w) => w[0]).join("").toUpperCase();
  return initials.length >= 2 ? initials : base;
}

function kpiCard(icon, title, rows, footer) {
  const body = rows.map(([k, v]) => `<div class="kpi-row"><span>${esc(k)}</span><span class="kpi-v">${v}</span></div>`).join("");
  return `<div class="kpi-card"><div class="kpi-head">${icon} ${esc(title)}</div>${body}${footer || ""}</div>`;
}

const _na = (v) => (v && String(v).trim() && v !== "—") ? esc(v) : '<span class="muted">n/a</span>';

function matrixRows(drugs) {
  if (!drugs || !drugs.length) return `<tr><td colspan="6" class="muted">No watchlist data — refresh the Watchlist tab.</td></tr>`;
  return drugs.map((d) => {
    const codes = rxCodes(d.restrictions);
    const codeChips = codes.length ? ` <span class="rx-codes">[${codes.join("/")}]</span>` : "";
    return `<tr>
      <td class="mx-drug">${esc(d.drug)}</td>
      <td>${_na(d.list_price)}</td>
      <td>${_na(d.market_cash_price)}</td>
      <td title="${esc(d.payer || "")}">${esc(shortPayer(d.payer))}</td>
      <td>${d.tier ? UI.tierBadge(d.tier) : '<span class="muted">—</span>'}${codeChips}</td>
      <td><a class="btn-mini" href="battlecard.html">View Script</a></td>
    </tr>`;
  }).join("");
}

const _MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function humanizeApproval(s) {
  s = String(s || "");
  s = s.replace(/SUPPL\s*AP/i, "Suppl. Approval").replace(/ORIG\s*AP/i, "Original Approval");
  s = s.replace(/\((\d{4})(\d{2})(\d{2})\)/, (m, y, mo) => `(${_MON[parseInt(mo, 10) - 1] || mo} ${y})`);
  return s;
}

function lifecycleStages(reg) {
  if (!reg || !reg.available) return [];
  const stages = [];
  if (reg.trial_id) stages.push({ date: "Trial complete", label: "Trial Complete", sub: reg.trial_id, kind: "done" });
  if (reg.approval_or_label_change) stages.push({ date: "Label update", label: "Label / Approval", sub: humanizeApproval(reg.approval_or_label_change).slice(0, 40), kind: "active" });
  stages.push({ date: new Date().toLocaleDateString("en-US", { month: "short", year: "numeric" }), label: "TODAY", sub: "Active", kind: "today" });
  const loe = reg.loss_of_exclusivity_year;
  if (loe) {
    const yr = parseInt(String(loe).match(/\d{4}/)?.[0] || "", 10);
    const gap = yr ? yr - new Date().getFullYear() : null;
    // "Runway" framing (matches the RUNWAY trigger) — protection remaining, not a vulnerability.
    if (gap && gap > 0) stages.push({ date: "Protected", label: "Exclusivity Runway", sub: `${gap} yrs protected`, kind: "gap" });
    stages.push({ date: String(loe), label: "Patent Expiration", sub: "Orange Book", kind: "loe" });
  }
  return stages;
}

function auditGroups(sources, hiringSnap) {
  const groups = [];
  const ob = (sources || []).filter((s) => /accessdata\.fda|fda\.gov|orange/i.test(s.url || ""));
  const pdf = (sources || []).filter((s) => /\.pdf|uhc|ibx|caremark|optum|express-scripts|cigna|aetna|humana|formulary/i.test(s.url || ""));
  if (ob.length) groups.push({ label: "📄 FDA Orange Book Registry", verified: `${ob.length} official patent log${ob.length === 1 ? "" : "s"}` });
  const jobs = (hiringSnap || {}).raw_jobs || [];
  if (jobs.length) {
    const items = jobs.slice(0, 5).map((j) => `${j.job_title || "Role"} — ${j.location || "—"}`);
    groups.push({ label: "🏢 LinkedIn Career Pipeline", verified: `${jobs.length} active records parsed`, items, open: true });
  }
  if (pdf.length) groups.push({ label: "📋 Payer Formulary PDF Documents", verified: `${pdf.length} formulary table${pdf.length === 1 ? "" : "s"} matched` });
  return groups;
}

function render(ov, wl) {
  const m = ov.modules;
  const ma = m.market_access, msg = m.messaging, hir = m.hiring, reg = m.regulatory;

  const drugQ = encodeURIComponent(ov.drug);
  const maCard = kpiCard("🏛️", "Market Access", [
    ["List Price", esc(ma.list_price || "—")],
    ["Payer", `<span title="${esc(ma.payer || "")}">${esc(shortPayer(ma.payer))}</span>`],
    ["Formulary", ma.tier ? UI.tierBadge(ma.tier) : '<span class="muted">—</span>'],
  ], `<a class="drill-btn" href="index.html?drug=${drugQ}">Full Breakdown →</a>`);
  const msgCard = kpiCard("💬", "Messaging Detected", [
    ["Sentiment", esc((msg.sentiment || "—")).replace(/^\w/, (c) => c.toUpperCase())],
    ["Drift Status", msg.drift_detected ? '<b style="color:#fca5a5">[ Detected ]</b>' : "[ Stable ]"],
    ["Confidence", msg.confidence ? Math.round(msg.confidence * 100) + "%" : "—"],
  ], `<div class="drill-row">
        <a class="drill-btn" href="messaging.html?drug=${drugQ}&competitor=${encodeURIComponent(ov.competitor || "")}">Messaging Detail →</a>
        <a class="drill-btn" href="messaging-watchlist.html">Msg Watchlist →</a>
      </div>`);
  const counts = stateCounts(hir.snapshot);
  const totalRoles = (hir.snapshot || {}).total_roles ?? (hir.available ? "—" : 0);
  const expCard = kpiCard("📈", "Field Expansion", [
    ["Total Open Roles", esc(String(totalRoles))],
    ["Hot Region", esc(hir.geographic_cluster || "—")],
    ["Sales Hires", esc(String(hir.sales ?? "—"))],
  ]);

  content.innerHTML = `
    <div class="dash-drughead">
      <h2>[ 💊 ${esc(ov.drug)} ] OVERVIEW</h2>
      <span id="threatPill" class="threat-pill MEDIUM">Threat Level: scoring…</span>
    </div>

    <div class="card alerts-card">
      <div class="card-head"><h2>⚡ Strategic Alerts — Commercial Triggers</h2>
        <span class="sub">cross-module correlation</span></div>
      <div class="card-body" id="alertsBody"><div class="muted">Analyzing cross-module signals…</div></div>
    </div>

    <div class="dash-grid">
      <div class="card score-card">
        <div class="kpi-head">Commercial Threat Score</div>
        <div id="gaugeBox">${UI.speedoGauge(50, "MEDIUM", "SCORING")}</div>
      </div>
      <div class="kpi-trio">${maCard}${msgCard}${expCard}</div>

      <a class="card map-card drill-card" href="hiring.html?drug=${drugQ}" title="Open full Hiring breakdown">
        <div class="card-head"><h2>Regional Field-Expansion Map</h2><span class="sub">click for full hiring breakdown →</span></div>
        <div class="card-body">
          <div id="geomap" class="geomap">Loading map…</div>
          <div class="geo-summary">${regionSummary(hir.snapshot)}</div>
        </div>
      </a>

      <div class="card matrix-card">
        <div class="card-head"><h2>Multi-Competitor Watchlist Matrix</h2>
          <a class="head-link" href="watchlist.html">Open Full Watchlist →</a></div>
        <div class="card-body">
          <table class="matrix">
            <thead><tr><th>Drug</th><th>List Price</th><th>GoodRx Cash</th><th>Ref. Payer</th><th>Formulary Status</th><th>Sales Counter</th></tr></thead>
            <tbody>${matrixRows(wl.drugs)}</tbody>
          </table>
          <div class="mx-note">List price shown where the manufacturer has disclosed it; GoodRx is the cash price.
            All drugs benchmarked vs the same reference payer (IBC · Independence Blue Cross).
            · <span class="sub">${(wl.drugs || []).length} drugs tracked</span></div>
        </div>
      </div>

      <a class="card timeline-card drill-card" href="regulatory.html?drug=${drugQ}" title="Open full Regulatory breakdown">
        <div class="card-head"><h2>Competitor Product Lifecycle Timeline</h2><span class="sub">click for full regulatory breakdown →</span></div>
        <div class="card-body">${UI.lifecycleTimeline(lifecycleStages(reg))}</div>
      </a>

      <div class="card playbook-card">
        <div class="pb-head">🎙️ Field Rep Playbook — Countering Formulary Friction</div>
        <div id="pbBody"><div class="muted">Generating battlecard…</div></div>
        <div class="pb-disclaimer">⚠️ AI-drafted starting point for a rep to review &amp; edit — not an approved medical claim.</div>
      </div>

      <a class="card influence-card drill-card" href="drug-profile.html?drug=${drugQ}" title="Open full KOL intelligence profile (beta)">
        <div class="card-head"><h2>💰 Influence &amp; KOL Network <span class="beta-tag sm">BETA</span></h2>
          <span class="sub">click for full KOL profile →</span></div>
        <div class="card-body" id="influenceBody"><div class="muted">Pulling public payment records…</div></div>
      </a>

      <div class="card audit-card">
        <div class="card-head"><h2>Data Verification &amp; Audit Trail</h2></div>
        <div class="card-body">${UI.auditTree(auditGroups(ov.sources, hir.snapshot))}${UI.sourceLegend()}</div>
      </div>
    </div>`;

  UI.wireCopyButtons(content);
  UI.usGeoMap(document.getElementById("geomap"), counts);
}

async function loadBattlecard(drug) {
  const pill = document.getElementById("threatPill");
  const gauge = document.getElementById("gaugeBox");
  const pb = document.getElementById("pbBody");
  try {
    const bc = await getJSON(`/battlecard?drug=${encodeURIComponent(drug)}`);
    const level = bc.threat_level || "MEDIUM";
    const score = SCORE[level] ?? 55;
    const dot = level === "HIGH" ? " 🔴" : level === "MEDIUM" ? " 🟠" : " 🟢";
    if (pill) { pill.className = `threat-pill ${level}`; pill.textContent = `Threat Level: ${level}${dot}`; }
    if (gauge) gauge.innerHTML = UI.speedoGauge(score, level);
    const tp = (bc.talking_points || [])[0];
    const txt = tp ? (tp.rep_counter || tp.why_it_matters) : (bc.bottom_line || "");
    if (pb) pb.innerHTML = txt ? UI.scriptCard(txt) : `<div class="muted">No script in battlecard.</div>`;
    UI.wireCopyButtons(pb);
  } catch (e) {
    if (pill) pill.textContent = "Threat Level: —";
    if (pb) pb.innerHTML = `<div class="muted">Battlecard unavailable right now.</div>`;
  }
}

async function loadIntel(drug) {
  const alerts = document.getElementById("alertsBody");
  const inf = document.getElementById("influenceBody");
  try {
    const op = await getJSON(`/open-payments?drug=${encodeURIComponent(drug)}`);
    if (inf) inf.innerHTML = UI.influencePanel(op);
  } catch (e) {
    if (inf) inf.innerHTML = `<div class="muted">Open Payments unavailable right now.</div>`;
  }
  try {
    const tr = await getJSON(`/triggers?drug=${encodeURIComponent(drug)}`);
    if (alerts) alerts.innerHTML = UI.aiBriefBanner(tr.ai_brief) + UI.triggerCards(tr.triggers);
  } catch (e) {
    if (alerts) alerts.innerHTML = `<div class="muted">Trigger analysis unavailable right now.</div>`;
  }
}

load();
