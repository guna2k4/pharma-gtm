// Phase 1 (upgraded): Market Access Intelligence dashboard.
// Calls POST /market-access and renders pricing + formulary + procurement +
// change detection, with per-field confidence and a raw-facts table (facts
// kept visually separate from interpretation).
const API_BASE = "";

const drugInput = document.getElementById("drugInput");
const goBtn = document.getElementById("goBtn");
const statusEl = document.getElementById("status");
const cardArea = document.getElementById("cardArea");

goBtn.addEventListener("click", run);
drugInput.addEventListener("keydown", (e) => e.key === "Enter" && run());

// Drill-down from the dashboard "Full Breakdown" button: ?drug= auto-loads.
(function autoLoadFromQuery() {
  const drug = new URLSearchParams(location.search).get("drug");
  if (drug) { drugInput.value = drug; run(); }
})();

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function confBar(c) {
  const pct = Math.round((c || 0) * 100);
  return `<div class="conf-row"><span>Confidence</span>
    <div class="conf-bar"><div class="conf-fill" style="width:${pct}%"></div></div>
    <span>${pct}%</span></div>`;
}
function modeBadge(mode) {
  return `<span class="mode ${mode === "live" ? "live" : "mock"}">${esc(mode)} data</span>`;
}

async function run() {
  const drug = drugInput.value.trim() || "Ozempic";
  goBtn.disabled = true;
  statusEl.textContent = `Monitoring market-access signals for "${drug}" across sources...`;
  cardArea.innerHTML = "";
  try {
    const res = await fetch(`${API_BASE}/market-access`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ drug }),
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    render(await res.json());
    statusEl.textContent = "";
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}. Is the backend running?`;
  } finally {
    goBtn.disabled = false;
  }
}

function procBadge(status) {
  if (status === "verified") return `<span class="mode live">verified ✓</span>`;
  if (status === "unverified_lead") return `<span class="mode mock">unverified lead</span>`;
  return "";
}
function procSignalLabel(pr) {
  if (pr.status === "verified") return "Detected (page-verified)";
  if (pr.status === "unverified_lead") return "Possible lead — not verified";
  return "None found";
}

function field(label, val) {
  if (val == null || val === "") return "";
  return `<div class="field"><span class="field-label">${esc(label)}</span><span class="field-val">${esc(val)}</span></div>`;
}

function render(d) {
  const p = d.pricing, f = d.formulary, pr = d.procurement, c = d.change_detection;

  const restrictions = (f.restrictions || [])
    .map((r) => `<span class="chip">${esc(r)}</span>`).join(" ") || "<span class='muted'>None listed</span>";

  const changeList = (c.what_changed || [])
    .map((x) => `<li>${esc(x)}</li>`).join("");

  const factRows = (d.raw_facts || []).map((x) => `
    <tr>
      <td>${esc(x.field)}</td>
      <td>${esc(x.value)}</td>
      <td><span class="chip">${esc(x.source_type)}</span></td>
      <td>${x.source_url ? `<a class="src-link" href="${esc(x.source_url)}" target="_blank" rel="noopener">link ↗</a>` : "—"}</td>
    </tr>`).join("");

  cardArea.innerHTML = `
    <div class="card">
      <div class="card-head">
        <div><h2>${esc(d.drug)} — Market Access</h2>
          <div class="sub">${esc(d.time_window)} · ${(d.source_urls||[]).length} sources cross-checked</div></div>
      </div>
      <div class="card-body">

        <!-- CHANGE DETECTION first: the validated conclusion -->
        <div class="block">
          <h3>Change Detection (validated)</h3>
          <ul class="change-list">${changeList}</ul>
          <div class="brief"><span class="brief-label">Why it matters</span> ${esc(c.why_it_matters)}</div>
          ${confBar(c.confidence)}
        </div>

        <!-- PRICING -->
        <div class="block">
          <h3>Pricing / WAC ${modeBadge("live")}</h3>
          ${field("List price", p.list_price)}
          ${p.list_price_status ? `<div class="field"><span class="field-label"></span><span class="field-val muted">↳ ${esc(p.list_price_status)} — not necessarily today's WAC</span></div>` : ""}
          ${field("GoodRx market price", p.market_cash_price)}
          ${field("Copay support", p.copay_support)}
          ${confBar(p.confidence)}
        </div>

        <!-- FORMULARY -->
        <div class="block">
          <h3>Formulary ${modeBadge(f.data_mode)} ${f.validated ? `<span class="mode live">verified ✓ ${Math.round((f.validation_score||0)*100)}%</span>` : `<span class="mode mock">unverified</span>`}</h3>
          ${field("Payer", f.payer)}
          ${field("Plan", f.plan_name)}
          ${field("Tier", f.tier)}
          <div class="field"><span class="field-label">Restrictions</span><span class="field-val">${restrictions}</span></div>
          ${field("Effective date", f.effective_date)}
          ${f.page_number ? field("Source", `${f.document_title || "PDF"} (p.${f.page_number})`) : ""}
          ${confBar(f.confidence)}
        </div>

        <!-- PROCUREMENT -->
        <div class="block">
          <h3>Procurement / RFP ${modeBadge(pr.data_mode)} ${procBadge(pr.status)}</h3>
          <div class="field"><span class="field-label">Signal</span><span class="field-val">${procSignalLabel(pr)}</span></div>
          ${pr.source_title ? `<div class="field"><span class="field-label">Source</span><span class="field-val">${pr.source_url ? `<a class="src-link" href="${esc(pr.source_url)}" target="_blank" rel="noopener">${esc(pr.source_title)} ↗</a>` : esc(pr.source_title)}</span></div>` : ""}
          ${(pr.matched_terms && pr.matched_terms.length) ? `<div class="field"><span class="field-label">Matched terms</span><span class="field-val">${pr.matched_terms.map((t)=>`<span class="chip">${esc(t)}</span>`).join(" ")}</span></div>` : ""}
          ${pr.evidence ? `<div class="field"><span class="field-label">Evidence</span><span class="field-val muted">"…${esc(pr.evidence)}…"</span></div>` : ""}
          ${confBar(pr.confidence)}
        </div>

        <!-- RAW FACTS (separated from interpretation) -->
        <div class="block">
          <h3>Raw Extracted Facts (pre-interpretation)</h3>
          <table class="data-table">
            <thead><tr><th>Field</th><th>Value</th><th>Source type</th><th>URL</th></tr></thead>
            <tbody>${factRows}</tbody>
          </table>
        </div>

        <div class="note">
          <strong>Enterprise note:</strong> raw facts above are extracted per source and
          cross-checked; the "Why it matters" conclusion is generated only after
          validation. Each source carries its own badge — <em>live</em> (verified live source),
          <em>mock</em> (simulated, pending a live URL), or <em>unverified lead</em> — so the
          provenance of every fact is explicit.
        </div>
      </div>
    </div>`;
}
