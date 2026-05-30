// Shared premium UI components (vanilla, no build step).
// Loaded before each page's own script.
window.UI = (function () {
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function threatClass(score) {
    return score >= 70 ? "HIGH" : score >= 40 ? "MEDIUM" : "LOW";
  }
  const THREAT_COLOR = { HIGH: "#ef4444", MEDIUM: "#f59e0b", LOW: "#22c55e" };

  // Semicircular SVG gauge. score 0-100, optional explicit level.
  function gauge(score, level, label) {
    score = Math.max(0, Math.min(100, Math.round(score || 0)));
    level = level || threatClass(score);
    const color = THREAT_COLOR[level] || "#22c55e";
    const r = 70, cx = 90, cy = 90, circ = Math.PI * r; // half circumference
    const dash = (score / 100) * circ;
    return `
    <div class="gauge">
      <svg viewBox="0 0 180 110" width="180" height="110">
        <path d="M20,90 A70,70 0 0 1 160,90" fill="none" stroke="#1e293b" stroke-width="14" stroke-linecap="round"/>
        <path d="M20,90 A70,70 0 0 1 160,90" fill="none" stroke="${color}" stroke-width="14"
              stroke-linecap="round" stroke-dasharray="${dash} ${circ}"/>
        <text x="90" y="80" text-anchor="middle" font-size="34" font-weight="800" fill="#f1f5f9">${score}</text>
      </svg>
      <div class="gauge-label" style="color:${color}">${esc(level)} ${esc(label || "THREAT")}</div>
    </div>`;
  }

  // Color-coded formulary tier badge.
  function tierBadge(tier) {
    const t = String(tier || "").toLowerCase();
    let cls = "gray", txt = tier || "Unknown";
    if (/specialty|tier e/.test(t)) { cls = "purple"; txt = tier + ""; }
    else if (/\b1\b|preferred/.test(t)) { cls = "green"; txt = tier + " · Preferred"; }
    else if (/\b2\b/.test(t)) { cls = "amber"; }
    else if (/\b[3-9]\b|non-?preferred|excluded/.test(t)) { cls = "red"; }
    return `<span class="tier-badge ${cls}">${esc(txt)}</span>`;
  }

  // Group source URLs into a clean "Sources & Methodology" ledger.
  function _sourceType(url) {
    const u = (url || "").toLowerCase();
    if (/accessdata\.fda|fda\.gov|orange/.test(u)) return ["FDA / Orange Book", "📄"];
    if (/clinicaltrials\.gov/.test(u)) return ["Clinical Trials", "🧪"];
    if (/linkedin\.com/.test(u)) return ["LinkedIn Jobs", "🏢"];
    if (/prnewswire|businesswire|reuters/.test(u)) return ["Press Releases", "📰"];
    if (/goodrx/.test(u)) return ["GoodRx", "💊"];
    if (/\.pdf|uhc|ibx|caremark|optum|express-scripts|cigna|aetna|humana|geha|formulary/.test(u))
      return ["Formulary / PBM PDFs", "📋"];
    if (/novocare|ozempic|wegovy|rybelsus|mounjaro|zepbound|trulicity|victoza|lilly/.test(u))
      return ["Brand / Manufacturer", "🏷️"];
    if (/medicaid|\.gov|procurement|rfp/.test(u)) return ["Procurement / Gov", "🏛️"];
    return ["Other", "🔗"];
  }

  function sourcesLedger(sources) {
    const urls = (sources || []).map((s) => (typeof s === "string" ? s : s.url)).filter(Boolean);
    if (!urls.length) return "";
    const groups = {};
    urls.forEach((u) => {
      const [label, icon] = _sourceType(u);
      (groups[label] = groups[label] || { icon, urls: [] }).urls.push(u);
    });
    const chips = Object.entries(groups).map(([label, g]) =>
      `${g.icon} ${g.urls.length} ${esc(label)}`).join("  |  ");
    const lists = Object.entries(groups).map(([label, g]) => `
      <div class="ledger-group"><strong>${g.icon} ${esc(label)} (${g.urls.length})</strong>
        ${g.urls.map((u) => `<a class="src-link" href="${esc(u)}" target="_blank" rel="noopener">${esc(u)} ↗</a>`).join("")}
      </div>`).join("");
    return `
      <details class="ledger">
        <summary>📚 Sources & Methodology Ledger — ${chips}</summary>
        <div class="ledger-body">${lists}</div>
      </details>`;
  }

  // Quote/speech-bubble card for a sales script + Copy button.
  function scriptCard(text) {
    const safe = esc(text);
    return `
      <div class="script-card">
        <span class="script-quote">“</span>
        <div class="script-text">${safe}</div>
        <button class="copy-btn" data-copy="${safe}" title="Copy script">📋 Copy</button>
      </div>`;
  }

  // Wire all copy buttons inside `root`.
  function wireCopyButtons(root) {
    (root || document).querySelectorAll(".copy-btn").forEach((b) => {
      b.addEventListener("click", () => {
        const txt = b.getAttribute("data-copy") || "";
        const tmp = document.createElement("textarea");
        tmp.innerHTML = txt; // unescape entities
        navigator.clipboard.writeText(tmp.value).then(() => {
          const old = b.textContent;
          b.textContent = "✓ Copied";
          setTimeout(() => (b.textContent = old), 1500);
        }).catch(() => {});
      });
    });
  }

  // ---- Speedometer gauge: multi-color arc + needle + 1/100 scale ---------
  function speedoGauge(score, level, label) {
    score = Math.max(0, Math.min(100, Math.round(score || 0)));
    level = level || threatClass(score);
    const cx = 100, cy = 100, r = 78, w = 16;
    // polar point on the 180°(left)->0°(right) top semicircle
    const pt = (pct) => {
      const a = Math.PI - (pct / 100) * Math.PI;
      return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
    };
    const seg = (p0, p1, col) => {
      const [x0, y0] = pt(p0), [x1, y1] = pt(p1);
      const large = (p1 - p0) > 50 ? 1 : 0;
      return `<path d="M${x0},${y0} A${r},${r} 0 ${large} 1 ${x1},${y1}"
              fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="butt"/>`;
    };
    const arcs = seg(0, 40, "#22c55e") + seg(40, 65, "#eab308")
               + seg(65, 82, "#f59e0b") + seg(82, 100, "#ef4444");
    const ang = Math.PI - (score / 100) * Math.PI;
    const nx = cx + (r - 6) * Math.cos(ang), ny = cy - (r - 6) * Math.sin(ang);
    const color = THREAT_COLOR[level] || "#22c55e";
    return `<div class="speedo">
      <svg viewBox="0 0 200 128" width="200">
        ${arcs}
        <line x1="${cx}" y1="${cy}" x2="${nx}" y2="${ny}" stroke="#f1f5f9" stroke-width="3" stroke-linecap="round"/>
        <circle cx="${cx}" cy="${cy}" r="6" fill="#f1f5f9"/>
        <text x="${cx}" y="${cy - 14}" text-anchor="middle" font-size="30" font-weight="800" fill="#f1f5f9">${score}</text>
        <text x="22" y="122" font-size="10" fill="#64748b">1</text>
        <text x="178" y="122" text-anchor="end" font-size="10" fill="#64748b">100</text>
      </svg>
      <div class="gauge-label" style="color:${color}">${esc(level)} ${esc(label || "THREAT")}</div>
    </div>`;
  }

  // ---- Expandable audit-trail tree ---------------------------------------
  // groups: [{label, count, verified, items?:[string], open?:bool}]
  function auditTree(groups) {
    groups = (groups || []).filter(Boolean);
    if (!groups.length) return `<div class="muted">No verified sources yet.</div>`;
    return `<div class="audit">${groups.map((g) => {
      const items = (g.items || []).map((it) => `<div class="audit-item">${esc(it)}</div>`).join("");
      return `<details class="audit-grp"${g.open ? " open" : ""}>
        <summary><span class="audit-tw"></span>${esc(g.label)}
          <span class="audit-verified">Verified: ${esc(g.verified || (g.count + " records"))}</span></summary>
        ${items ? `<div class="audit-items">${items}</div>` : ""}
      </details>`;
    }).join("")}</div>`;
  }

  // ---- Schematic US tile-grid map, shaded by per-state count -------------
  // Not geographically exact: each state is a labeled tile placed in a
  // West->East / North->South schematic. Honest data viz, no fake blobs.
  const _GRID = {
    AK:[0,0], ME:[0,10],
    VT:[1,9], NH:[1,10],
    WA:[2,1], ID:[2,2], MT:[2,3], ND:[2,4], MN:[2,5], WI:[2,6], MI:[2,7], NY:[2,8], RI:[2,9], MA:[2,10],
    OR:[3,1], NV:[3,2], WY:[3,3], SD:[3,4], IA:[3,5], IL:[3,6], IN:[3,7], OH:[3,8], PA:[3,9], NJ:[3,10],
    CA:[4,1], UT:[4,2], CO:[4,3], NE:[4,4], MO:[4,5], KY:[4,6], WV:[4,7], VA:[4,8], MD:[4,9], CT:[4,10],
    AZ:[5,2], NM:[5,3], KS:[5,4], AR:[5,5], TN:[5,6], NC:[5,7], SC:[5,8], DE:[5,9], DC:[5,10],
    OK:[6,4], LA:[6,5], MS:[6,6], AL:[6,7], GA:[6,8],
    HI:[7,0], TX:[7,4], FL:[7,9],
  };

  // counts: { ST: n }. Returns SVG markup. `unit` labels the metric (role/KOL).
  function usHiringMap(counts, unit) {
    counts = counts || {};
    unit = unit || "role";
    const max = Math.max(1, ...Object.values(counts));
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    const cell = 38, gap = 5, cols = 11, rows = 8;
    const w = cols * (cell + gap), h = rows * (cell + gap);
    let tiles = "";
    for (const [st, [r, c]] of Object.entries(_GRID)) {
      const n = counts[st] || 0;
      const t = n / max;                       // 0..1 intensity
      const x = c * (cell + gap), y = r * (cell + gap);
      const fill = n ? `rgba(239,68,68,${0.18 + 0.72 * t})` : "#1e293b";
      const isTop = top && st === top[0] && n > 0;
      const stroke = isTop ? "#f87171" : "#334155";
      const txtCol = t > 0.45 ? "#fff" : "#94a3b8";
      tiles += `<g class="mtile${n ? " has" : ""}" data-state="${st}" data-count="${n}">
        <title>${st}: ${n} ${unit}${n === 1 ? "" : "s"}</title>
        <rect x="${x}" y="${y}" width="${cell}" height="${cell}" rx="6"
              fill="${fill}" stroke="${stroke}" stroke-width="${isTop ? 2 : 1}"
              ${isTop ? 'class="mtile-glow"' : ""}/>
        <text x="${x + cell / 2}" y="${y + cell / 2 - 2}" text-anchor="middle"
              font-size="11" font-weight="700" fill="${txtCol}">${st}</text>
        ${n ? `<text x="${x + cell / 2}" y="${y + cell / 2 + 11}" text-anchor="middle"
              font-size="9" fill="${txtCol}">${n}</text>` : ""}
      </g>`;
    }
    const legend = top && top[1] > 0
      ? `<div class="map-legend"><span class="dot"></span>Hottest: <b>${esc(top[0])}</b> · ${top[1]} ${unit}s &nbsp;|&nbsp; shaded by ${unit} count per state</div>`
      : `<div class="map-legend muted">No geo-tagged ${unit}s yet.</div>`;
    return `<div class="usmap">
      <svg viewBox="0 0 ${w} ${h}" width="100%" preserveAspectRatio="xMidYMid meet">${tiles}</svg>
      ${legend}</div>`;
  }

  // ---- Combined competitive-pressure choropleth (hiring + KOL spend) -----
  // hiring={ST:roles}, kol={ST:dollars}. Shades by a blended, separately-
  // normalized pressure score; callouts show BOTH raw metrics (honest).
  async function usDualMap(el, hiring, kol) {
    hiring = hiring || {}; kol = kol || {};
    if (!el) return;
    const states_all = Object.keys({ ...hiring, ...kol });
    const hMax = Math.max(1, ...Object.values(hiring));
    const kMax = Math.max(1, ...Object.values(kol));
    const score = (st) => 0.5 * ((hiring[st] || 0) / hMax) + 0.5 * ((kol[st] || 0) / kMax);
    try {
      if (typeof d3 === "undefined" || typeof topojson === "undefined") throw new Error("no d3");
      const us = _atlasCache || (_atlasCache = await d3.json(_ATLAS));
      const feats = topojson.feature(us, us.objects.states).features;
      const W = 640, H = 400;
      const proj = d3.geoAlbersUsa().fitSize([W, H], topojson.feature(us, us.objects.states));
      const path = d3.geoPath(proj);
      let paths = "", labels = "";
      const ranked = states_all.sort((a, b) => score(b) - score(a));
      const topSet = new Set(ranked.slice(0, 4));
      feats.forEach((f) => {
        const st = _FIPS[f.id];
        const sc = st ? score(st) : 0;
        const fill = sc > 0 ? `rgba(168,85,247,${0.15 + 0.8 * sc})` : "#1e293b";  // purple = blended
        const isTop = st && topSet.has(st) && sc > 0;
        paths += `<path d="${path(f)}" fill="${fill}" stroke="${isTop ? "#d8b4fe" : "#0f172a"}"
                  stroke-width="${isTop ? 1.6 : 0.6}">
                  <title>${st || ""}: ${hiring[st] || 0} roles · ${_usd(kol[st] || 0)} KOL spend</title></path>`;
      });
      ranked.slice(0, 4).forEach((st) => {
        const f = feats.find((s) => _FIPS[s.id] === st);
        if (!f) return;
        const c = path.centroid(f);
        if (!c[0]) return;
        const nearRight = c[0] > W * 0.82;
        const anchor = nearRight ? "end" : "start";
        const dx = nearRight ? -6 : 6;
        labels += `<g><circle cx="${c[0]}" cy="${c[1]}" r="2.5" fill="#e9d5ff"/>
          <text x="${c[0] + dx}" y="${c[1] - 4}" text-anchor="${anchor}" font-size="10.5" font-weight="700" fill="#e9d5ff">${esc(st)} · ${hiring[st] || 0}r · ${_usd(kol[st] || 0)}</text></g>`;
      });
      el.innerHTML = `<svg viewBox="-8 0 ${W + 16} ${H}" width="100%" preserveAspectRatio="xMidYMid meet">${paths}${labels}</svg>
        <div class="map-legend"><span class="dot" style="background:#a855f7"></span>Blended pressure = hiring activity + KOL spend per state · callouts show <b>roles</b> &amp; <b>$ KOL</b></div>`;
    } catch (e) {
      // offline fallback: blended tile grid (reuse usHiringMap on a 0-100 score)
      const blended = {};
      states_all.forEach((st) => { blended[st] = Math.round(score(st) * 100); });
      el.innerHTML = usHiringMap(blended, "pt");
    }
  }

  // ---- Horizontal regulatory lifecycle timeline --------------------------
  // stages: [{label, sub, kind}] where kind ∈ done|active|today|gap|loe.
  function lifecycleTimeline(stages) {
    stages = (stages || []).filter(Boolean);
    if (!stages.length) return `<div class="muted">No regulatory milestones yet — run the Regulatory tab.</div>`;
    const icon = { done: "🧪", active: "🏷️", today: "📍", gap: "⏳", loe: "🏆" };
    const nodes = stages.map((s, i) => {
      const linkCls = (stages[i + 1] && stages[i + 1].kind === "gap") || s.kind === "gap" ? "lc-link dashed" : "lc-link";
      return `
      <div class="lc-node lc-${esc(s.kind || "done")}">
        <div class="lc-date">${esc(s.date || "")}</div>
        <div class="lc-dot">${icon[s.kind] || "•"}</div>
        <div class="lc-label">${esc(s.label)}</div>
        ${s.sub ? `<div class="lc-sub">${esc(s.sub)}</div>` : ""}
      </div>${i < stages.length - 1 ? `<div class="${linkCls}"></div>` : ""}`;
    }).join("");
    return `<div class="lifecycle">${nodes}</div>`;
  }

  // ---- Commercial trigger / strategic alert cards ------------------------
  const _TRIGGER_ICON = { VULNERABILITY: "🎯", PREDICTIVE: "🚀", INFLUENCE: "💰", RUNWAY: "🔒" };
  function triggerCards(triggers) {
    triggers = triggers || [];
    if (!triggers.length) return `<div class="muted">No cross-module triggers firing right now — signals are steady.</div>`;
    return `<div class="triggers">${triggers.map((t) => `
      <div class="trigger sev-${esc((t.severity || "LOW").toLowerCase())}">
        <div class="trg-head">
          <span class="trg-icon">${_TRIGGER_ICON[t.type] || "⚡"}</span>
          <span class="trg-title">${esc(t.title)}</span>
          <span class="trg-sev">${esc(t.severity)}</span>
        </div>
        <div class="trg-summary">${esc(t.summary)}</div>
        ${(t.evidence || []).map((e) => `<div class="trg-ev">▸ ${esc(e)}</div>`).join("")}
        <div class="trg-action"><b>Action:</b> ${esc(t.recommended_action)}</div>
      </div>`).join("")}</div>`;
  }

  // ---- AI reasoning brief (decision-engine narrative over triggers) ------
  // Friendly model labels (hide raw API ids like "claude-sonnet-4-5-20250929").
  function _modelName(id) {
    const s = String(id || "").toLowerCase();
    if (s.includes("claude") && s.includes("sonnet")) return "Claude Sonnet 4.5";
    if (s.includes("gpt-4o-mini")) return "GPT-4o-mini";
    if (s.includes("deepseek")) return "DeepSeek-R1";
    if (s.includes("gemini")) return "Gemini";
    return id;
  }
  const _DECISION = { ACT: "#ef4444", PREPARE: "#f59e0b", MONITOR: "#22c55e" };
  function aiBriefBanner(brief) {
    if (!brief || !brief.priority_action) return "";
    const dec = String(brief.decision || "PREPARE").toUpperCase();
    const col = _DECISION[dec] || "#f59e0b";
    const by = brief.generated_by === "llm_reasoning"
      ? `🤖 AI reasoning${brief.model ? " · " + esc(_modelName(brief.model)) : ""}`
      : "rule-based";
    return `<div class="aibrief" style="border-left-color:${col}">
      <div class="aibrief-top">
        <span class="aibrief-dec" style="background:${col}">${esc(dec)}</span>
        <span class="aibrief-head">${esc(brief.headline || "")}</span>
        <span class="aibrief-by">${by}</span>
      </div>
      <div class="aibrief-action"><b>Do first:</b> ${esc(brief.priority_action)}</div>
      ${brief.rationale ? `<div class="aibrief-why">${esc(brief.rationale)}</div>` : ""}
    </div>`;
  }

  // ---- KOL / influence-spend panel (Open Payments) -----------------------
  function _usd(n) {
    n = Number(n) || 0;
    if (n >= 1e6) return "$" + (n / 1e6).toFixed(1) + "M";
    if (n >= 1e3) return "$" + Math.round(n / 1e3) + "K";
    return "$" + n;
  }
  // "Other"/blank nature -> General / Admin (covers older cached snapshots).
  function _natLabel(n) {
    n = (n || "").trim();
    return (!n || n.toLowerCase() === "other") ? "General / Admin" : n;
  }
  // Honest provenance badge: Open Payments is a government API, not Bright Data.
  const GOV_BADGE = `<span class="prov gov" title="US government API — not scraped">🏛️ Gov API</span>`;
  function influencePanel(op) {
    if (!op || !op.total_amount) return `<div class="muted">No Open Payments data yet.</div>`;
    const mode = op.data_mode === "live" ? ` <span class="mode live">live</span>` : ` <span class="mode mock">sample</span>`;
    const nStates = (op.by_state || []).length;
    const nKols = (op.top_kols || []).length;
    const states = (op.by_state || []).slice(0, 6).map((s) =>
      `<div class="inf-row"><span>${esc(s.state)}</span><b>${_usd(s.amount)}</b><span class="inf-n">${s.payments} pmts</span></div>`).join("");
    const kols = (op.top_kols || []).slice(0, 5).map((k) =>
      `<div class="kol-row"><div><b>${esc(k.name)}</b> <span class="kol-st">${esc(k.state)}</span>
        <div class="kol-sp">${esc(k.specialty || "")}</div></div>
        <div class="kol-amt">${_usd(k.amount)}<div class="kol-nat">${esc(_natLabel(k.top_nature))}</div></div></div>`).join("");
    return `
      <div class="inf-summary">${esc(op.manufacturer || "")} · ${_usd(op.total_amount)} disclosed speaker/consulting spend (${op.program_year})${mode} ${GOV_BADGE}</div>
      <div class="inf-cols">
        <div><div class="inf-sub">Top states by influence spend (of ${nStates})</div>${states}</div>
        <div><div class="inf-sub">Top KOLs of ${nKols} (public Open Payments record)</div>${kols}</div>
      </div>`;
  }

  // ---- Source provenance legend ------------------------------------------
  // Honest attribution: which layer actually fetched each kind of data.
  function sourceLegend() {
    return `<div class="src-legend">
      <span><i class="sdot bd"></i> Bright Data — live web scrape (pricing, messaging, hiring)</span>
      <span><i class="sdot gov"></i> Gov API — CMS Open Payments &amp; FDA Orange Book</span>
      <span><i class="sdot ai"></i> AI/ML API — extraction &amp; reasoning</span>
    </div>`;
  }

  // ---- Real geographic US choropleth (d3 + us-atlas, async) --------------
  const _FIPS = { "01":"AL","02":"AK","04":"AZ","05":"AR","06":"CA","08":"CO","09":"CT","10":"DE","11":"DC","12":"FL","13":"GA","15":"HI","16":"ID","17":"IL","18":"IN","19":"IA","20":"KS","21":"KY","22":"LA","23":"ME","24":"MD","25":"MA","26":"MI","27":"MN","28":"MS","29":"MO","30":"MT","31":"NE","32":"NV","33":"NH","34":"NJ","35":"NM","36":"NY","37":"NC","38":"ND","39":"OH","40":"OK","41":"OR","42":"PA","44":"RI","45":"SC","46":"SD","47":"TN","48":"TX","49":"UT","50":"VT","51":"VA","53":"WA","54":"WV","55":"WI","56":"WY" };
  const _ATLAS = "https://cdn.jsdelivr.net/npm/us-atlas@3/states-10m.json";
  let _atlasCache = null;

  // Render a real US map into `el`. counts={ST:n}. callouts auto from top states.
  // Falls back to the tile-grid if d3/topojson/atlas are unavailable (offline).
  async function usGeoMap(el, counts, unit) {
    counts = counts || {};
    unit = unit || "role";
    if (!el) return;
    if (typeof d3 === "undefined" || typeof topojson === "undefined") {
      el.innerHTML = usHiringMap(counts, unit); return;
    }
    try {
      const us = _atlasCache || (_atlasCache = await d3.json(_ATLAS));
      const states = topojson.feature(us, us.objects.states).features;
      const max = Math.max(1, ...Object.values(counts));
      const W = 640, H = 400;
      const proj = d3.geoAlbersUsa().fitSize([W, H], topojson.feature(us, us.objects.states));
      const path = d3.geoPath(proj);
      const topName = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
      let paths = "", labels = "";
      states.forEach((f) => {
        const st = _FIPS[f.id];
        const n = (st && counts[st]) || 0;
        const t = n / max;
        // Lighter base so the full US shape reads; data states glow red.
        const fill = n ? `rgba(239,68,68,${0.28 + 0.62 * t})` : "#2b3a52";
        const isTop = topName && st === topName[0] && n > 0;
        const stroke = isTop ? "#fca5a5" : "#64748b";   // visible state borders
        paths += `<path d="${path(f)}" fill="${fill}" stroke="${stroke}"
                  stroke-width="${isTop ? 1.8 : 0.7}" ${isTop ? 'class="geo-glow"' : ""}>
                  <title>${st || ""}: ${n} ${unit}${n === 1 ? "" : "s"}</title></path>`;
      });
      // callouts for top 4 states with data — anchor inward near the edges so
      // east/west-coast labels never clip outside the card.
      Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 4).forEach(([st, n]) => {
        const f = states.find((s) => _FIPS[s.id] === st);
        if (!f) return;
        const c = path.centroid(f);
        if (!c[0]) return;
        const nearRight = c[0] > W * 0.82;
        const anchor = nearRight ? "end" : "start";
        const dx = nearRight ? -6 : 6;
        labels += `<g class="geo-callout"><circle cx="${c[0]}" cy="${c[1]}" r="2.5" fill="#fde68a"/>
          <text x="${c[0] + dx}" y="${c[1] - 4}" text-anchor="${anchor}" font-size="11" font-weight="700" fill="#fde68a">${esc(st)} · ${n}</text></g>`;
      });
      const topN = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
      const legend = topN
        ? `<div class="map-legend"><span class="dot"></span>Darker = more ${esc(unit)}s · hottest <b>${esc(topN[0])}</b> (${topN[1]})</div>`
        : "";
      el.innerHTML = `<svg viewBox="-8 0 ${W + 16} ${H}" width="100%" preserveAspectRatio="xMidYMid meet">${paths}${labels}</svg>${legend}`;
    } catch (e) {
      el.innerHTML = usHiringMap(counts, unit); // offline / CDN failure
    }
  }

  return { esc, threatClass, gauge, speedoGauge, tierBadge, sourcesLedger, scriptCard,
           wireCopyButtons, usHiringMap, usGeoMap, lifecycleTimeline, auditTree,
           triggerCards, influencePanel, aiBriefBanner, sourceLegend, usDualMap };
})();
