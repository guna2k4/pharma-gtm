// Sales Battlecard: pulls /battlecard and renders a field-ready card.
const API_BASE = "";
const drugInput = document.getElementById("drugInput");
const goBtn = document.getElementById("goBtn");
const statusEl = document.getElementById("status");
const content = document.getElementById("content");

goBtn.addEventListener("click", load);
drugInput.addEventListener("keydown", (e) => e.key === "Enter" && load());

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

async function load() {
  const drug = drugInput.value.trim() || "Ozempic";
  goBtn.disabled = true;
  statusEl.textContent = `Generating battlecard for ${drug}…`;
  content.innerHTML = "";
  try {
    const res = await fetch(`${API_BASE}/battlecard?drug=${encodeURIComponent(drug)}`);
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    render(await res.json());
    statusEl.textContent = "";
  } catch (e) {
    statusEl.textContent = `Error: ${e.message}. Is the backend running?`;
  } finally {
    goBtn.disabled = false;
  }
}

function render(d) {
  const cls = d.threat_level || "MEDIUM";
  const score = cls === "HIGH" ? 85 : cls === "MEDIUM" ? 55 : 25;

  const situation = (d.situation || [])
    .map((s) => `<div class="field"><span class="field-label">${esc(s.module)}</span><span class="field-val">${esc(s.fact)}</span></div>`)
    .join("") || "<div class='muted'>No module data yet — run the module tabs first.</div>";

  // Each talking point: move + why + a stylized rep SCRIPT card with Copy.
  const tps = (d.talking_points || []).map((t, i) => `
    <div class="tp">
      <div class="tp-head"><span class="tp-num">${i + 1}</span><span class="tp-cat">${esc(t.category)}</span></div>
      <div class="field"><span class="field-label">They're doing</span><span class="field-val">${esc(t.competitor_move)}</span></div>
      <div class="field"><span class="field-label">Why it matters</span><span class="field-val">${esc(t.why_it_matters)}</span></div>
      <div class="rep-label">🎙️ Rep script</div>
      ${UI.scriptCard(t.rep_counter || "")}
    </div>`).join("") || "<div class='muted'>No talking points — populate the modules first.</div>";

  content.innerHTML = `
    <div class="card">
      <div class="bc-hero">
        ${UI.gauge(score, cls)}
        <div class="bc-hero-body">
          <h2>${esc(d.competitor)} — ${esc(d.drug)} Battlecard</h2>
          <div class="sub">Generated ${esc(d.generated_at)}</div>
          ${d.headline ? `<div class="bc-headline">${esc(d.headline)}</div>` : ""}
        </div>
      </div>
      <div class="card-body">
        <div class="block"><h3>Competitor Situation</h3>${situation}</div>
        <div class="block"><h3>Talking Points — ordered by impact</h3>${tps}</div>
        ${d.bottom_line ? `<div class="brief"><span class="brief-label">Bottom line</span> ${esc(d.bottom_line)}</div>` : ""}
        <div class="pb-disclaimer">⚠️ AI-drafted starting point for a rep to review &amp; edit — not an approved medical claim.</div>
        ${UI.sourcesLedger(d.sources)}
      </div>
    </div>`;

  UI.wireCopyButtons(content);
}

load();
