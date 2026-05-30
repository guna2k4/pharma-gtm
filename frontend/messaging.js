// Calls the backend /messaging endpoint and renders one messaging card.
const API_BASE = "";

const drugInput = document.getElementById("drugInput");
const compInput = document.getElementById("compInput");
const msgBtn = document.getElementById("msgBtn");
const statusEl = document.getElementById("status");
const cardArea = document.getElementById("cardArea");

msgBtn.addEventListener("click", runScrape);
[drugInput, compInput].forEach((el) =>
  el.addEventListener("keydown", (e) => {
    if (e.key === "Enter") runScrape();
  })
);

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

async function runScrape() {
  const drug = drugInput.value.trim() || "Ozempic";
  const competitor = compInput.value.trim() || "Novo Nordisk";

  msgBtn.disabled = true;
  statusEl.textContent = `Scraping ${competitor} messaging for "${drug}"...`;
  cardArea.innerHTML = "";

  try {
    const res = await fetch(`${API_BASE}/messaging`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ drug, competitor }),
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    const data = await res.json();
    statusEl.textContent = "";
    renderCard(data);
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}. Is the backend running?`;
  } finally {
    msgBtn.disabled = false;
  }
}

// Pretty labels + ordering for each signal type.
const SIGNAL_META = {
  savings_offer: { title: "Savings Offer", icon: "💰", tag: "NovoCare" },
  prescribing_info: { title: "Prescribing / Safety", icon: "⚕️", tag: "Product page" },
  press_release: { title: "Press Release", icon: "📰", tag: "Newsroom" },
};

const FIELD_LABELS = {
  claim_text: "Claim",
  savings_text: "Savings",
  access_text: "Access",
  safety_text: "Safety",
  launch_or_announcement_text: "Announcement",
  publish_date: "Published",
};

function renderSignal(sig) {
  const meta = SIGNAL_META[sig.source_type] || {
    title: sig.source_type,
    icon: "•",
    tag: "",
  };

  const rows = Object.keys(FIELD_LABELS)
    .filter((k) => sig[k])
    .map(
      (k) => `<div class="field">
                <span class="field-label">${FIELD_LABELS[k]}</span>
                <span class="field-val">${esc(sig[k])}</span>
              </div>`
    )
    .join("");

  const link = sig.source_url
    ? `<a class="src-link" href="${esc(sig.source_url)}" target="_blank" rel="noopener">Source ↗</a>`
    : "";

  return `
    <div class="signal">
      <div class="signal-head">
        <span class="signal-title">${meta.icon} ${esc(meta.title)}</span>
        <span class="tag">${esc(meta.tag)}</span>
      </div>
      ${rows || "<div class='field'><span class='field-val muted'>No text extracted</span></div>"}
      <div class="signal-src">${link}</div>
    </div>`;
}

const CLAIM_LABELS = {
  claim_type: "Claim type",
  core_claim: "Core claim",
  savings_offer: "Savings offer",
  access_message: "Access message",
  safety_message: "Safety message",
  price_announcement: "Price announcement",
  efficacy_framing: "Efficacy framing",
  audience: "Audience",
  cta: "Call to action",
  proof_point: "Proof point",
  kol_authority_mentions: "KOL / authority",
};

function renderClaims(claims) {
  if (!claims) return "";
  const rows = Object.keys(CLAIM_LABELS)
    .filter((k) => claims[k] && claims[k].value)
    .map((k) => {
      const c = claims[k];
      const link = c.source_url
        ? `<a class="src-link" href="${esc(c.source_url)}" target="_blank" rel="noopener">src ↗</a>`
        : "";
      const conf = c.confidence ? `<span class="muted"> · ${Math.round(c.confidence * 100)}%</span>` : "";
      return `<div class="field">
                <span class="field-label">${esc(CLAIM_LABELS[k])}</span>
                <span class="field-val">${esc(c.value)}${conf} ${link}</span>
              </div>`;
    })
    .join("");
  return rows ? `<div class="block"><h3>Marketing Claims (structured)</h3>${rows}</div>` : "";
}

function renderDrift(drift) {
  if (!drift) return "";
  const changed = (drift.what_changed || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const cls = drift.drift_detected ? "MEDIUM" : "LOW";
  return `<div class="block">
    <h3>Message Drift <span class="sentiment ${cls}">${drift.drift_detected ? "DRIFT DETECTED" : "STABLE"}</span></h3>
    <ul class="change-list">${changed}</ul>
    ${drift.why_it_matters ? `<div class="brief"><span class="brief-label">Why it matters</span> ${esc(drift.why_it_matters)}</div>` : ""}
  </div>`;
}

// Auto-load from ?drug= so the Overview drill-down lands ready.
(function () {
  const params = new URLSearchParams(location.search);
  const q = params.get("drug");
  const c = params.get("competitor");
  if (q) drugInput.value = q;
  if (c) compInput.value = c;
  if (q) runScrape();
})();

function renderCard(d) {
  const sentiment = d.message_sentiment || "neutral";
  const conf = (d.confidence_score != null ? d.confidence_score : 0);
  const confPct = Math.round(conf * 100);
  const signalsHtml = (d.signals || []).map(renderSignal).join("");

  cardArea.innerHTML = `
    <div class="card">
      <div class="card-head">
        <div>
          <h2>${esc(d.drug || "Unknown")} — Messaging</h2>
          <div class="sub">${esc(d.competitor || "")} · ${esc(d.date || "")}</div>
        </div>
        <span class="sentiment ${esc(sentiment)}">${esc(sentiment.toUpperCase())}</span>
      </div>
      <div class="card-body">
        ${d.executive_summary ? `<div class="brief"><span class="brief-label">Brief</span> ${esc(d.executive_summary)}</div>` : ""}
        <div class="conf-row">
          <span>Confidence</span>
          <div class="conf-bar"><div class="conf-fill" style="width:${confPct}%"></div></div>
          <span>${confPct}%</span>
          <span class="scored-by">scored by ${esc(d.scored_by || "rule_based")}</span>
        </div>
        ${renderDrift(d.drift)}
        ${renderClaims(d.claims)}
        <div class="block"><h3>Raw Signals (facts)</h3>${signalsHtml}</div>
        <div class="note">
          <strong>Messaging Intelligence.</strong> Structured claims + raw signals are
          extracted from public sources; <em>Message Drift</em> alerts only when the
          MEANING changes vs the last snapshot, not for minor wording edits.
        </div>
      </div>
    </div>`;
}
