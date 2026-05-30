// If you open index.html through the FastAPI server (http://localhost:8000)
// this relative URL works as-is. If you open the file directly, point it
// at the backend, e.g. "http://localhost:8000".
const API_BASE = "";

const drugInput = document.getElementById("drugInput");
const scrapeBtn = document.getElementById("scrapeBtn");
const statusEl = document.getElementById("status");
const cardArea = document.getElementById("cardArea");

scrapeBtn.addEventListener("click", runScrape);
drugInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") runScrape();
});

async function runScrape() {
  const drug = drugInput.value.trim();
  if (!drug) {
    statusEl.textContent = "Please enter a drug name.";
    return;
  }

  scrapeBtn.disabled = true;
  statusEl.textContent = `Scraping pricing for "${drug}"...`;
  cardArea.innerHTML = "";

  try {
    const res = await fetch(`${API_BASE}/scrape`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ drug }),
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    const data = await res.json();
    statusEl.textContent = "";
    renderCard(data);
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}. Is the backend running?`;
  } finally {
    scrapeBtn.disabled = false;
  }
}

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])
  );
}

function renderCard(d) {
  const g = d.sources.goodrx;
  const p = d.sources.pr_newswire;

  // --- GoodRx = PATIENT-FACING MARKET PRICE (cash / coupon), NOT list price ---
  const priceRows = [];
  if (g.lowest_price)
    priceRows.push(
      `<div class="price-row lowest"><span>Lowest cash price (with GoodRx coupon) ⭐</span><span>${esc(g.lowest_price)}/mo</span></div>`
    );
  if (g.retail_price)
    priceRows.push(
      `<div class="price-row"><span>Average retail cash price (GoodRx)</span><span>${esc(g.retail_price)}/mo</span></div>`
    );
  if (g.discount)
    priceRows.push(
      `<div class="price-row"><span>Coupon discount vs GoodRx retail</span><span>${esc(g.discount)} off</span></div>`
    );

  // Pharmacies available (names only — GoodRx randomises per-store prices)
  const pharmPills = (g.pharmacies || [])
    .map((name) => `<span class="pill">${esc(name)}</span>`)
    .join("");

  const savings = g.savings
    ? `<span class="pill">${esc(g.savings)}</span>`
    : "";

  // --- Two pricing layers side-by-side (the key correction) ---
  const futureListVal = p.price_info
    ? `${esc(p.price_info)}`
    : "—";
  const futureListWhen = p.effective_date
    ? `effective ${esc(p.effective_date)}`
    : (d.price_change_detected ? "announced" : "no announcement");
  const layers = `
    <div class="layers">
      <div class="layer now">
        <div class="layer-tag">TODAY · market price</div>
        <div class="layer-val">${g.lowest_price ? esc(g.lowest_price) + "/mo" : "—"}</div>
        <div class="layer-sub">GoodRx cash / coupon price (active now)</div>
      </div>
      <div class="layer future">
        <div class="layer-tag">FUTURE · list price</div>
        <div class="layer-val">${futureListVal}${p.price_info ? "/mo" : ""}</div>
        <div class="layer-sub">Manufacturer list price · ${futureListWhen}</div>
      </div>
    </div>`;

  // --- Official MANUFACTURER LIST PRICE (from PR Newswire announcement) ---
  let listBlock = "";
  if (d.price_change_detected) {
    const link = p.source_url
      ? `<a class="src-link" href="${esc(p.source_url)}" target="_blank" rel="noopener">View release ↗</a>`
      : "";
    const metaBits = [];
    if (p.date) metaBits.push(`Announced ${esc(p.date)}`);
    if (p.effective_date)
      metaBits.push(`<strong>Effective ${esc(p.effective_date)}</strong>`);
    listBlock = `
      <div class="block">
        <h3>Official Manufacturer List Price <span class="tag">announced · future</span></h3>
        <div class="change-box">
          <div class="headline">${esc(p.headline || "Pricing announcement")}</div>
          ${p.price_info ? `<div>New list price: <strong>${esc(p.price_info)}</strong></div>` : ""}
          ${p.snippet ? `<div>${esc(p.snippet)}</div>` : ""}
          <div class="meta">${metaBits.join(" · ")} ${link}</div>
          ${p.effective_date ? `<div class="meta">⚠️ This list-price cut is not active yet — it takes effect on ${esc(p.effective_date)}.</div>` : ""}
        </div>
      </div>`;
  } else {
    listBlock = `
      <div class="block">
        <h3>Official Manufacturer List Price <span class="tag">announced · future</span></h3>
        <div class="meta">No recent list-price announcement found.</div>
      </div>`;
  }

  cardArea.innerHTML = `
    <div class="card">
      <div class="card-head">
        <div>
          <h2>${esc(d.drug || "Unknown")}</h2>
          <div class="sub">${esc(d.competitor || "")}${d.dosage ? " · " + esc(d.dosage) : ""}</div>
        </div>
        <span class="threat ${esc(d.threat_level)}">${esc(d.threat_level)} THREAT</span>
      </div>
      <div class="card-body">
        ${layers}
        <div class="block">
          <h3>Current Cash / Coupon Market Price <span class="tag">GoodRx · today</span></h3>
          ${priceRows.join("") || "<div class='price-row'>No price data found</div>"}
        </div>
        ${pharmPills ? `<div class="block"><h3>Pharmacies Available</h3>${pharmPills}</div>` : ""}
        ${savings ? `<div class="block"><h3>Manufacturer Savings Program</h3>${savings}</div>` : ""}
        ${listBlock}
        <div class="note">
          <strong>These are two separate pricing layers — both matter:</strong>
          <ul>
            <li><strong>Current market price</strong> (GoodRx): the cash/coupon price a
              patient pays <em>today</em>. GoodRx coupons are <em>not</em> manufacturer
              prices — they reflect contracted PBM / pharmacy coupon rates.</li>
            <li><strong>Official list price</strong> (PR Newswire): the manufacturer's
              announced list price${p.effective_date ? `, which takes effect ${esc(p.effective_date)} and is <em>not active yet</em>` : ""}.</li>
          </ul>
        </div>
      </div>
    </div>`;
}
