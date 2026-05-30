// Multi-drug Market Access watchlist: grid of summary cards + background refresh.
const API_BASE = "";

const refreshBtn = document.getElementById("refreshBtn");
const statusEl = document.getElementById("status");
const grid = document.getElementById("grid");
const modal = document.getElementById("modal");
const modalBody = document.getElementById("modalBody");
document.getElementById("modalClose").addEventListener("click", () => modal.classList.add("hidden"));
modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.add("hidden"); });

let pollTimer = null;
let lastData = [];

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function threatFromConf(c) { return c >= 0.8 ? "HIGH" : c >= 0.5 ? "MEDIUM" : "LOW"; }

async function load() {
  const res = await fetch(`${API_BASE}/watchlist`);
  const data = await res.json();
  lastData = data.drugs || [];
  renderGrid(lastData);
  renderStatus(data.status);
  return data.status;
}

function renderStatus(s) {
  if (!s) { statusEl.textContent = ""; return; }
  if (s.running) {
    statusEl.textContent = `Refreshing… ${s.done}/${s.total}${s.current ? " (" + s.current + ")" : ""}`;
  } else if (s.finished_at) {
    statusEl.textContent = `Last refreshed: ${new Date(s.finished_at * 1000).toLocaleString()}`;
  } else {
    statusEl.textContent = "";
  }
}

function changeFlag(arr) {
  if (!arr || !arr.length) return "";
  const txt = arr.join(" ").toLowerCase();
  if (txt.includes("baseline")) return `<span class="chip">baseline</span>`;
  if (txt.includes("no material")) return `<span class="chip">no change</span>`;
  return `<span class="chip manufacturing">change ⚠</span>`;
}

function card(d) {
  if (!d.has_data) {
    return `<div class="sumcard empty">
      <div class="sumcard-head"><h3>${esc(d.drug)}</h3></div>
      <div class="muted">No data yet — click Refresh All.</div>
    </div>`;
  }
  const restr = (d.restrictions || []).map((r) => `<span class="chip">${esc(r)}</span>`).join(" ")
                || "<span class='muted'>none</span>";
  const proc = d.procurement_found ? "verified ✓"
             : (d.procurement_status === "unverified_lead" ? "lead" : "none");
  return `<div class="sumcard" data-drug="${esc(d.drug)}">
    <div class="sumcard-head">
      <h3>${esc(d.drug)}</h3>
      <span class="mode ${d.formulary_verified ? "live" : "mock"}">${d.formulary_verified ? "verified" : "unverified"}</span>
    </div>
    <div class="sumrow"><span>List price</span><b>${esc(d.list_price || "—")}</b></div>
    <div class="sumrow"><span>GoodRx</span><b>${esc(d.market_cash_price || "—")}</b></div>
    <div class="sumrow"><span>Tier</span><b>${esc(d.tier || "—")}</b></div>
    <div class="sumrow"><span>Payer</span><b>${esc(d.payer || "—")}</b></div>
    <div class="sumrow"><span>Restrictions</span><span>${restr}</span></div>
    <div class="sumrow"><span>Procurement</span><b>${proc}</b></div>
    <div class="sumrow"><span>Change</span><span>${changeFlag(d.what_changed)}</span></div>
    <button class="details-btn" data-drug="${esc(d.drug)}">View details →</button>
  </div>`;
}

function renderGrid(drugs) {
  grid.innerHTML = drugs.map(card).join("");
  grid.querySelectorAll(".details-btn").forEach((b) =>
    b.addEventListener("click", () => openDetail(b.dataset.drug)));
}

function field(label, val) {
  if (val == null || val === "") return "";
  return `<div class="field"><span class="field-label">${esc(label)}</span><span class="field-val">${esc(val)}</span></div>`;
}

function openDetail(drug) {
  const d = lastData.find((x) => x.drug === drug);
  if (!d || !d.snapshot) return;
  const s = d.snapshot, p = s.pricing, f = s.formulary, pr = s.procurement, c = s.change_detection;
  const restr = (f.restrictions || []).map((r) => `<span class="chip">${esc(r)}</span>`).join(" ") || "none";
  modalBody.innerHTML = `
    <h2>${esc(s.drug)} — Market Access</h2>
    <div class="sub">${esc(s.time_window || "")} · captured ${esc(s.captured_at || "")}</div>
    <div class="block"><h3>Change Detection</h3>
      <ul class="change-list">${(c.what_changed||[]).map((x)=>`<li>${esc(x)}</li>`).join("")}</ul>
      <div class="brief"><span class="brief-label">Why it matters</span> ${esc(c.why_it_matters||"")}</div>
    </div>
    <div class="block"><h3>Pricing</h3>
      ${field("List price", p.list_price)}
      ${p.list_price_status ? `<div class="field"><span class="field-label"></span><span class="field-val muted">↳ ${esc(p.list_price_status)}</span></div>` : ""}
      ${field("GoodRx market price", p.market_cash_price)}
      ${field("Copay support", p.copay_support)}
    </div>
    <div class="block"><h3>Formulary ${f.validated ? '<span class="mode live">verified ✓</span>' : '<span class="mode mock">unverified</span>'}</h3>
      ${field("Payer", f.payer)} ${field("Plan", f.plan_name)} ${field("Tier", f.tier)}
      <div class="field"><span class="field-label">Restrictions</span><span class="field-val">${restr}</span></div>
      ${field("Effective date", f.effective_date)}
      ${f.page_number ? field("Source", `${f.document_title||"PDF"} (p.${f.page_number})`) : ""}
    </div>
    <div class="block"><h3>Procurement / RFP</h3>
      ${field("Signal", pr.signal_found ? "Detected (verified)" : (pr.status === "unverified_lead" ? "Possible lead" : "None found"))}
      ${pr.source_title ? `<div class="field"><span class="field-label">Source</span><span class="field-val">${pr.source_url ? `<a class="src-link" href="${esc(pr.source_url)}" target="_blank" rel="noopener">${esc(pr.source_title)} ↗</a>` : esc(pr.source_title)}</span></div>` : ""}
    </div>`;
  modal.classList.remove("hidden");
}

async function refresh() {
  refreshBtn.disabled = true;
  await fetch(`${API_BASE}/watchlist/refresh`, { method: "POST" });
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    const st = await load();
    if (!st || !st.running) {
      clearInterval(pollTimer);
      refreshBtn.disabled = false;
    }
  }, 3000);
}

refreshBtn.addEventListener("click", refresh);
load();
