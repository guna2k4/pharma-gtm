// Multi-drug Messaging watchlist: grid of summary cards + background refresh.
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

async function load() {
  const res = await fetch(`${API_BASE}/messaging-watchlist`);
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

function srcDots(status) {
  // small live/pending indicators for product/savings/safety/press
  return ["product", "savings", "safety", "press"].map((k) => {
    const v = (status || {})[k];
    const cls = v === "live" ? "live" : "mock";
    return `<span class="mode ${cls}" title="${k}">${k[0].toUpperCase()}</span>`;
  }).join(" ");
}

function card(d) {
  if (!d.has_data) {
    return `<div class="sumcard empty">
      <div class="sumcard-head"><h3>${esc(d.drug)}</h3></div>
      <div class="muted">No data yet — click Refresh All.</div></div>`;
  }
  const sent = (d.sentiment || "neutral").toLowerCase();
  return `<div class="sumcard">
    <div class="sumcard-head">
      <h3>${esc(d.drug)}</h3>
      <span class="sentiment ${esc(sent)}">${esc((d.sentiment || "—").toUpperCase())}</span>
    </div>
    <div class="sumrow"><span>Competitor</span><b>${esc(d.competitor || "—")}</b></div>
    <div class="sumrow"><span>Claim type</span><b>${esc(d.claim_type || "—")}</b></div>
    <div class="sumrow"><span>Savings</span><b>${esc((d.savings_offer || "—").slice(0, 40))}</b></div>
    <div class="sumrow"><span>Drift</span><b>${d.drift_detected ? "DETECTED ⚠" : "stable"}</b></div>
    <div class="sumrow"><span>Sources</span><span>${srcDots(d.source_status)}</span></div>
    <div class="sumrow"><span>Confidence</span><b>${Math.round((d.confidence || 0) * 100)}%</b></div>
    <button class="details-btn" data-drug="${esc(d.drug)}">View details →</button>
  </div>`;
}

function renderGrid(drugs) {
  grid.innerHTML = drugs.map(card).join("");
  grid.querySelectorAll(".details-btn").forEach((b) =>
    b.addEventListener("click", () => openDetail(b.dataset.drug)));
}

const CLAIM_LABELS = {
  claim_type: "Claim type", core_claim: "Core claim", savings_offer: "Savings offer",
  access_message: "Access message", safety_message: "Safety message",
  price_announcement: "Price announcement", efficacy_framing: "Efficacy framing",
  audience: "Audience", cta: "Call to action", proof_point: "Proof point",
  kol_authority_mentions: "KOL / authority",
};

function openDetail(drug) {
  const d = lastData.find((x) => x.drug === drug);
  if (!d || !d.snapshot) return;
  const s = d.snapshot, claims = s.claims || {}, drift = s.drift || {};
  const claimRows = Object.keys(CLAIM_LABELS)
    .filter((k) => claims[k] && claims[k].value)
    .map((k) => {
      const c = claims[k];
      const link = c.source_url ? `<a class="src-link" href="${esc(c.source_url)}" target="_blank" rel="noopener">src ↗</a>` : "";
      const conf = c.confidence ? `<span class="muted"> · ${Math.round(c.confidence * 100)}%</span>` : "";
      return `<div class="field"><span class="field-label">${esc(CLAIM_LABELS[k])}</span><span class="field-val">${esc(c.value)}${conf} ${link}</span></div>`;
    }).join("");

  modalBody.innerHTML = `
    <h2>${esc(s.drug)} — Messaging</h2>
    <div class="sub">${esc(s.competitor || "")} · ${esc(s.date || "")}</div>
    ${s.executive_summary ? `<div class="brief"><span class="brief-label">Brief</span> ${esc(s.executive_summary)}</div>` : ""}
    <div class="block"><h3>Message Drift <span class="sentiment ${drift.drift_detected ? "MEDIUM" : "LOW"}">${drift.drift_detected ? "DRIFT" : "STABLE"}</span></h3>
      <ul class="change-list">${(drift.what_changed || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    </div>
    <div class="block"><h3>Marketing Claims (structured)</h3>${claimRows || "<div class='muted'>No claims extracted.</div>"}</div>`;
  modal.classList.remove("hidden");
}

async function refresh() {
  refreshBtn.disabled = true;
  await fetch(`${API_BASE}/messaging-watchlist/refresh`, { method: "POST" });
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    const st = await load();
    if (!st || !st.running) { clearInterval(pollTimer); refreshBtn.disabled = false; }
  }, 4000);
}

refreshBtn.addEventListener("click", refresh);
load();
