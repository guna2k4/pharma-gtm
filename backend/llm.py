"""
llm.py
Sentiment + confidence scoring for the messaging card.

Primary: Google Gemini (when GEMINI_API_KEY is set).
Fallback: rule-based keyword scoring (always available, offline).
"""

import json
import math
import re
import time

import requests

from config import (AIML_API_KEY, AIML_BASE_URL, AIML_MODEL_FAST,
                    AIML_MODEL_REASONING, AIML_EMBED_MODEL,
                    AIML_TIMEOUT_FAST, AIML_TIMEOUT_REASONING,
                    GEMINI_API_KEY, GEMINI_MODEL, USE_LLM)

_VALID = {"positive", "defensive", "aggressive", "neutral"}


# ===========================================================================
#  Unified LLM call — AI/ML API (OpenAI-compatible), tiered model routing.
#
#  One key, three tiers (see config): FAST for high-volume extraction/summary,
#  REASONING for high-value synthesis, EMBED for semantic similarity. A short
#  per-tier timeout means a slow/stuck provider degrades to the rule-based
#  fallback INSTANTLY instead of hanging the dashboard.
# ===========================================================================

def _chat(prompt: str, max_tokens: int = 500, model: str | None = None,
          timeout: int | None = None) -> str | None:
    """Return the model's text reply, or None on failure.

    model    : AI/ML model id (defaults to the FAST tier).
    timeout  : seconds (defaults to FAST tier; reasoning models get longer).
    """
    model = model or AIML_MODEL_FAST
    if timeout is None:
        timeout = (AIML_TIMEOUT_REASONING if model == AIML_MODEL_REASONING
                   else AIML_TIMEOUT_FAST)
    # 1. AI/ML API (OpenAI-compatible chat completions). Retry once on a
    #    transient failure (rapid back-to-back calls can occasionally drop).
    if AIML_API_KEY.strip():
        for _attempt in range(2):
            try:
                r = requests.post(
                    f"{AIML_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {AIML_API_KEY}",
                             "Content-Type": "application/json"},
                    json={"model": model,
                          "messages": [{"role": "user", "content": prompt}],
                          "max_tokens": max_tokens, "temperature": 0.2},
                    timeout=timeout,
                )
                if r.ok:
                    return r.json()["choices"][0]["message"]["content"]
            except Exception:
                pass
            time.sleep(1.0)
    # 2. Gemini fallback.
    if GEMINI_API_KEY.strip():
        try:
            from google import genai
            client = genai.Client(api_key=GEMINI_API_KEY)
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            return resp.text
        except Exception:
            pass
    return None


def _chat_json(prompt: str, max_tokens: int = 500, model: str | None = None,
               timeout: int | None = None) -> dict | None:
    """Call the LLM and parse the first JSON object from its reply."""
    raw = _chat(prompt, max_tokens, model=model, timeout=timeout)
    if not raw:
        return None
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except (json.JSONDecodeError, ValueError):
        return None


# ---- EMBED tier: semantic similarity --------------------------------------

def embed(texts: list[str], timeout: int | None = None) -> list[list[float]] | None:
    """Return embedding vectors for `texts`, or None on failure."""
    if not AIML_API_KEY.strip() or not texts:
        return None
    try:
        r = requests.post(
            f"{AIML_BASE_URL}/embeddings",
            headers={"Authorization": f"Bearer {AIML_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": AIML_EMBED_MODEL, "input": texts},
            timeout=timeout or AIML_TIMEOUT_FAST,
        )
        if r.ok:
            return [d["embedding"] for d in r.json()["data"]]
    except Exception:
        pass
    return None


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity of two equal-length vectors (0..1 for embeddings)."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return round(dot / (na * nb), 4) if na and nb else 0.0


def semantic_similarity(text_a: str, text_b: str) -> float | None:
    """Embedding-based similarity between two blobs. None if unavailable."""
    text_a, text_b = (text_a or "").strip(), (text_b or "").strip()
    if not text_a or not text_b:
        return None
    vecs = embed([text_a[:4000], text_b[:4000]])
    if not vecs or len(vecs) != 2:
        return None
    return cosine(vecs[0], vecs[1])


# ---- REASONING tier: synthesis narrative ----------------------------------

def reason_json(prompt: str, max_tokens: int = 900) -> dict | None:
    """High-value synthesis using the REASONING model; falls back to the FAST
    model if the reasoning model errors, then to None (caller uses rules)."""
    d = _chat_json(prompt, max_tokens=max_tokens, model=AIML_MODEL_REASONING)
    if d:
        return d
    return _chat_json(prompt, max_tokens=max_tokens, model=AIML_MODEL_FAST)


def _rule_based(signals: list[dict]) -> dict:
    """Keyword heuristic used when no LLM key is configured."""
    blob = " ".join(
        str(v) for s in signals for v in s.values() if isinstance(v, str)
    ).lower()

    aggressive = any(
        w in blob for w in ["slash", "cut", "lowest", "beat", "outperform", "50%"]
    )
    defensive = any(
        w in blob for w in ["unchanged", "still", "safety", "side effect",
                            "warning", "do not use", "thyroid"]
    )
    positive = any(
        w in blob for w in ["save", "savings", "afford", "as little as",
                            "access", "support", "expand"]
    )

    if aggressive:
        sentiment = "aggressive"
    elif positive and not defensive:
        sentiment = "positive"
    elif defensive:
        sentiment = "defensive"
    else:
        sentiment = "neutral"

    # Confidence = fraction of meaningful fields that were filled.
    filled = sum(
        1 for s in signals for k, v in s.items()
        if k not in ("source_type", "source_url") and v
    )
    total = sum(
        1 for s in signals for k in s
        if k not in ("source_type", "source_url")
    )
    confidence = round(filled / total, 2) if total else 0.0

    # Simple analyst-style summary built from what we actually extracted.
    has_savings = any(s.get("savings_text") or s.get("claim_text") for s in signals)
    has_safety = any(s.get("safety_text") for s in signals)
    has_press = any(s.get("launch_or_announcement_text") for s in signals)
    bits = []
    if has_savings:
        bits.append("leads with patient affordability / savings messaging")
    if has_press:
        bits.append("backed by an official list-price announcement")
    if has_safety:
        bits.append("paired with mandated safety disclosures")
    summary = (
        "Competitor messaging " + ", ".join(bits) + "."
        if bits else "Limited public messaging signal detected."
    )
    return {
        "message_sentiment": sentiment,
        "confidence_score": confidence,
        "executive_summary": summary,
    }


def _llm_messaging(signals: list[dict], drug: str) -> dict | None:
    """Ask the LLM for sentiment + confidence + a brief. None on failure."""
    prompt = (
        "You are a pharma competitive-intelligence analyst writing a brief "
        f"about the drug '{drug}'. Below are public messaging signals we "
        "scraped (savings, safety, press). Using ONLY the facts in the "
        "signals (do NOT invent numbers or claims, do NOT mention any other "
        "drug brand), produce a compact JSON object:\n"
        '{"message_sentiment": one of positive|defensive|aggressive|neutral, '
        '"confidence_score": 0.0-1.0, '
        '"executive_summary": "2-3 sentence analyst summary of the '
        'competitor messaging posture and what it signals"}\n\n'
        f"SIGNALS:\n{json.dumps(signals, indent=2)}"
    )
    data = _chat_json(prompt)
    if not data:
        return None
    sentiment = str(data.get("message_sentiment", "")).lower().strip()
    if sentiment not in _VALID:
        return None
    score = max(0.0, min(1.0, float(data.get("confidence_score", 0) or 0)))
    summary = str(data.get("executive_summary", "")).strip() or None
    return {
        "message_sentiment": sentiment,
        "confidence_score": round(score, 2),
        "executive_summary": summary,
    }


def score_messaging(signals: list[dict], drug: str = "the drug") -> dict:
    """Return {message_sentiment, confidence_score, executive_summary, scored_by}."""
    if USE_LLM:
        result = _llm_messaging(signals, drug)
        if result:
            result["scored_by"] = "llm"
            # Fall back to a rule-based summary if the model omitted one.
            if not result.get("executive_summary"):
                result["executive_summary"] = _rule_based(signals)["executive_summary"]
            return result
    result = _rule_based(signals)
    result["scored_by"] = "rule_based"
    return result


# ===========================================================================
#  GTM brief — hiring + regulatory interpretations + combined threat
# ===========================================================================

def _gtm_rule_based(hiring: dict, regulatory: dict, competitor: str) -> dict:
    """Deterministic interpretations + scores when no LLM is available."""
    sig = hiring.get("signals", hiring)  # support new + legacy schema
    s = sig.get("sales_hiring", sig.get("sales_roles_opened", 0))
    ma = sig.get("medical_affairs_hiring", sig.get("medical_affairs_roles_opened", 0))
    mfg = sig.get("manufacturing_hiring", sig.get("manufacturing_roles_opened", 0))
    region = sig.get("geographic_cluster", "the US")
    exp_score = hiring.get("expansion_signal_score", 0)

    if s >= 3 and (ma >= 1 or mfg >= 1):
        hire_interp = (
            f"Aggressive regional launch detected in {region}: {s} sales + "
            f"{ma} medical-affairs roles indicate an active field build-out."
        )
    elif s >= 2:
        hire_interp = f"Commercial expansion underway in {region} ({s} sales roles opened)."
    elif mfg >= 1:
        hire_interp = "Manufacturing/supply scale-up signal — capacity investment."
    else:
        hire_interp = "No strong hiring expansion signal detected."
    hire_conf = round(min(0.95, 0.4 + exp_score / 150), 2)

    status = (regulatory.get("trial_status") or "").lower()
    phase = regulatory.get("trial_phase") or ""
    reg_score = regulatory.get("regulatory_impact_score", 0)
    if "completed" in status or regulatory.get("approval_or_label_change"):
        reg_interp = (
            "Pipeline progression / approval activity detected; potential new "
            "indication could increase addressable market (TAM)."
        )
    elif "terminated" in status or "suspended" in status:
        reg_interp = "Trial setback (terminated/suspended) — reduced near-term threat."
    elif "3" in phase:
        reg_interp = f"Phase 3 program active ({regulatory.get('trial_id','')}); late-stage pipeline pressure."
    else:
        reg_interp = "Ongoing clinical activity; monitor for status changes."
    reg_conf = round(min(0.95, 0.4 + reg_score / 150), 2)

    combined = round((exp_score * 0.5) + (reg_score * 0.5))
    return {
        "hiring_interpretation": hire_interp,
        "hiring_confidence": hire_conf,
        "regulatory_interpretation": reg_interp,
        "regulatory_confidence": reg_conf,
        "combined_threat_score": combined,
        "executive_summary": (
            f"{competitor}: {hire_interp} {reg_interp}"
        ),
        "scored_by": "rule_based",
    }


def _gtm_llm(hiring: dict, regulatory: dict, competitor: str) -> dict | None:
    prompt = (
        "You are a pharma GTM competitive-intelligence analyst at a RIVAL company "
        f"tracking competitor '{competitor}'. Using ONLY the facts in the JSON below "
        "(do not invent data), write a brief FROM OUR perspective — every "
        "interpretation should read as a threat/opportunity for US and imply our "
        "counter-move; do NOT praise or give advice to the competitor. Return ONLY "
        "compact JSON with keys:\n"
        '{"hiring_interpretation": "1-2 sentences: what their hiring/expansion means '
        'for us", "hiring_confidence": 0.0-1.0, '
        '"regulatory_interpretation": "1-2 sentences: what their clinical/regulatory '
        'signal means for our position", '
        '"regulatory_confidence": 0.0-1.0, '
        '"combined_threat_score": 0-100, '
        '"executive_summary": "2-3 sentence combined GTM threat brief for our team"}\n\n'
        f"HIRING_SIGNALS:\n{json.dumps(hiring, default=str)}\n\n"
        f"REGULATORY_SIGNALS:\n{json.dumps(regulatory, default=str)}"
    )
    d = _chat_json(prompt, max_tokens=600)
    if not d or not d.get("hiring_interpretation"):
        return None
    d["hiring_confidence"] = round(max(0.0, min(1.0, float(d.get("hiring_confidence", 0) or 0))), 2)
    d["regulatory_confidence"] = round(max(0.0, min(1.0, float(d.get("regulatory_confidence", 0) or 0))), 2)
    d["combined_threat_score"] = int(max(0, min(100, int(float(d.get("combined_threat_score", 0) or 0)))))
    d["scored_by"] = "llm"
    return d


def gtm_analysis(hiring: dict, regulatory: dict, competitor: str) -> dict:
    """Return interpretations + confidences + combined_threat_score + summary."""
    if USE_LLM:
        result = _gtm_llm(hiring, regulatory, competitor)
        if result:
            return result
    return _gtm_rule_based(hiring, regulatory, competitor)


# ===========================================================================
#  Market Access — interpretation AFTER cross-source validation
# ===========================================================================

def extract_formulary(page_text: str, doc_title: str, drug: str) -> dict | None:
    """
    Use Gemini to extract clean structured formulary fields STRICTLY from the
    provided PDF text (no invented data). Returns None if LLM unavailable/fails
    so the caller can fall back to regex extraction.
    """
    if not USE_LLM:
        return None
    prompt = (
        "You are extracting facts from a payer drug-formulary document. "
        f"Using ONLY the text below, extract the formulary entry for the "
        f"drug '{drug}'. Do NOT invent values; if a field is not present in "
        'the text, use "" (or [] for restrictions). Return ONLY compact JSON:\n'
        '{"payer": "the health plan / PBM name", '
        '"plan_name": "specific plan or document name", '
        '"tier": "e.g. Tier 2", '
        '"restrictions": ["Prior Authorization"|"Step Therapy"|"Quantity Limit"|"Excluded / Non-formulary"], '
        '"effective_date": "Month D, YYYY"}\n\n'
        f"DOCUMENT TITLE: {doc_title}\n\nDOCUMENT TEXT:\n{page_text[:6000]}"
    )
    d = _chat_json(prompt, max_tokens=300)
    if not d:
        return None

    # Guard: drop values where the model echoed the prompt's placeholder hints
    # instead of a real extracted value.
    _PLACEHOLDERS = ("health plan / pbm", "pbm name", "specific plan",
                     "document name", "month d", "e.g.")

    def _clean(v: str) -> str:
        v = (v or "").strip()
        return "" if any(p in v.lower() for p in _PLACEHOLDERS) else v

    restr = d.get("restrictions") or []
    if isinstance(restr, str):
        restr = [restr] if restr else []
    restr = [str(x).strip() for x in restr if str(x).strip()
             and not any(p in str(x).lower() for p in _PLACEHOLDERS)]
    return {
        "payer": _clean(d.get("payer")),
        "plan_name": _clean(d.get("plan_name")),
        "tier": _clean(d.get("tier")),
        "restrictions": restr,
        "effective_date": _clean(d.get("effective_date")),
    }


# Structured claim fields, kept DISTINCT and each tied to its correct source.
_CLAIM_FIELDS = ["core_claim", "savings_offer", "access_message",
                 "safety_message", "price_announcement", "efficacy_framing",
                 "audience", "cta", "proof_point", "claim_type",
                 "kol_authority_mentions"]


def _clean_claim(val: str) -> str:
    val = (val or "").strip()
    val = re.sub(r"\(semaglutide\)\s*injection[^.]*?(mg[,\s]*)+", "", val, flags=re.I)
    val = re.sub(r"\bNovoCare\b", "", val).strip(" -|·")
    if len(val) > 200:
        val = val[:200].rsplit(" ", 1)[0] + "…"
    return val


def _llm_extract_fields(text: str, drug: str, fields: dict[str, str]) -> dict:
    """Extract a specific set of fields from ONE source's text (grounded)."""
    if not text.strip():
        return {}
    desc = "\n".join(f"- {k}: {v}" for k, v in fields.items())
    spec = ", ".join(f'"{k}":""' for k in fields)
    prompt = (
        f"Extract these fields about '{drug}' using ONLY the text below. Be "
        "concise (one short sentence each, ~20 words max). Do NOT invent; if a "
        'field is absent use "". Exclude page titles, formulation lists, and '
        "navigation.\n" + desc +
        f'\nReturn ONLY compact JSON: {{{spec}}}\n\nTEXT:\n{text[:4000]}'
    )
    d = _chat_json(prompt, max_tokens=400) or {}
    return {k: _clean_claim(str(d.get(k) or "")) for k in fields}


def extract_claims(signals: list[dict], drug: str) -> dict | None:
    """
    PER-SOURCE extraction so each claim field is tied to the CORRECT source
    page (savings -> savings page, safety -> prescribing page, price -> press).
    Confidence is higher when a field comes from its expected source type.
    """
    if not USE_LLM:
        return None

    claims = {f: {"value": "", "source_url": "", "confidence": 0.0}
              for f in _CLAIM_FIELDS}

    def setf(name, value, src, conf):
        if value and not claims[name]["value"]:
            claims[name] = {"value": value, "source_url": src, "confidence": conf}

    # Process product_page first so its core_claim wins over weaker mentions.
    ordered = sorted(signals,
                     key=lambda s: 0 if s.get("source_type") == "product_page" else 1)

    for sig in ordered:
        st = sig.get("source_type")
        src = sig.get("source_url", "")
        text = " ".join(str(sig.get(k, "") or "") for k in
                        ("claim_text", "savings_text", "access_text",
                         "safety_text", "launch_or_announcement_text"))

        if st == "product_page":
            r = _llm_extract_fields(text, drug, {
                "core_claim": "the main marketing value proposition",
                "efficacy_framing": "how effectiveness / clinical benefit is framed",
                "proof_point": "any specific stat/number/proof point",
                "audience": "who it targets (patients/HCPs/payers)",
                "kol_authority_mentions": "named experts/guidelines/authorities",
            })
            setf("core_claim", r.get("core_claim"), src, 0.85)
            setf("efficacy_framing", r.get("efficacy_framing"), src, 0.85)
            setf("proof_point", r.get("proof_point"), src, 0.75)
            setf("audience", r.get("audience"), src, 0.8)
            setf("kol_authority_mentions", r.get("kol_authority_mentions"), src, 0.8)

        elif st == "savings_offer":
            r = _llm_extract_fields(text, drug, {
                "savings_offer": "the patient savings/copay dollar offer",
                "access_message": "the access/delivery/coverage support message",
                "cta": "the explicit call to action only",
                "audience": "who it targets (patients/HCPs/payers)",
                "core_claim": "the main value proposition if explicitly stated, else empty",
                "proof_point": "any specific number/stat/proof if stated, else empty",
            })
            setf("savings_offer", r.get("savings_offer"), src, 0.9)
            setf("access_message", r.get("access_message"), src, 0.9)
            setf("cta", r.get("cta"), src, 0.85)
            setf("audience", r.get("audience"), src, 0.8)
            setf("core_claim", r.get("core_claim"), src, 0.65)
            setf("proof_point", r.get("proof_point"), src, 0.7)

        elif st == "prescribing_info":
            r = _llm_extract_fields(text, drug, {
                "safety_message": "the safety / tolerability / warning message",
                "core_claim": "the drug's stated indication or main claim if present, else empty",
                "efficacy_framing": "how effectiveness is framed if stated, else empty",
            })
            setf("safety_message", r.get("safety_message"), src, 0.9)
            setf("core_claim", r.get("core_claim"), src, 0.7)
            setf("efficacy_framing", r.get("efficacy_framing"), src, 0.7)

        elif st == "press_release":
            r = _llm_extract_fields(text, drug, {
                "price_announcement": "the price / list-price announcement",
            })
            setf("price_announcement", r.get("price_announcement"), src, 0.85)

        elif st == "product_page":
            r = _llm_extract_fields(text, drug, {
                "core_claim": "the main marketing value proposition",
                "efficacy_framing": "how effectiveness/benefit is framed",
                "proof_point": "any specific stat/number/proof point",
                "audience": "who it targets (patients/HCPs/payers)",
                "kol_authority_mentions": "named experts/guidelines/authorities",
            })
            setf("core_claim", r.get("core_claim"), src, 0.85)
            setf("efficacy_framing", r.get("efficacy_framing"), src, 0.85)
            setf("proof_point", r.get("proof_point"), src, 0.75)
            setf("audience", r.get("audience"), src, 0.8)
            setf("kol_authority_mentions", r.get("kol_authority_mentions"), src, 0.8)

        elif st == "conference_abstract":
            # "Pre-website" scientific intel — the efficacy story that drops at
            # ADA/EASD/Obesity Week months before brand pages update.
            r = _llm_extract_fields(text, drug, {
                "efficacy_framing": "how clinical effectiveness / trial results are framed",
                "proof_point": "the key numeric result or endpoint (e.g. % reduction)",
                "core_claim": "the main scientific conclusion stated as a claim",
            })
            setf("efficacy_framing", r.get("efficacy_framing"), src, 0.82)
            setf("proof_point", r.get("proof_point"), src, 0.82)
            setf("core_claim", r.get("core_claim"), src, 0.78)

    # Derive claim_type (rule-based label from which fields are populated).
    types = []
    if claims["savings_offer"]["value"] or claims["access_message"]["value"]:
        types.append("access / affordability")
    if claims["efficacy_framing"]["value"]:
        types.append("efficacy")
    if claims["safety_message"]["value"]:
        types.append("safety disclosure")
    if claims["price_announcement"]["value"]:
        types.append("pricing")
    if types:
        claims["claim_type"] = {"value": " + ".join(types),
                                "source_url": "", "confidence": 0.75}
    return claims


def detect_message_drift(prev_claims: dict | None, curr_claims: dict,
                         drug: str) -> dict:
    """
    Compare prior vs current claims and flag drift ONLY when the MEANING changes
    (not minor wording). Returns {drift_detected, what_changed, why_it_matters,
    confidence}.
    """
    if not prev_claims:
        return {"drift_detected": False,
                "what_changed": ["Baseline messaging snapshot established."],
                "why_it_matters": "First capture; no prior messaging to compare.",
                "confidence": 0.5}

    # Semantic-similarity signal (EMBED tier): compares the MEANING of prior vs
    # current claims, not the wording. ~1.0 = same message; lower = real shift.
    def _blob(claims: dict) -> str:
        return " ".join((claims.get(k) or {}).get("value", "") for k in _CLAIM_FIELDS).strip()

    sim = semantic_similarity(_blob(prev_claims), _blob(curr_claims))

    if USE_LLM:
        prompt = (
            "You are a competitive-intelligence analyst at a RIVAL company watching "
            f"the competitor that markets '{drug}'. Compare their PRIOR vs CURRENT "
            "marketing claims. Decide if the MEANING changed (a real shift in the "
            "claim, efficacy/safety framing, audience, or CTA) — IGNORE minor "
            "rewording. For 'why_it_matters', write from OUR strategic perspective: "
            "what this competitor change means for US and what we should do about it "
            "— NEVER praise or advise the competitor. Return ONLY compact JSON: "
            '{"drift_detected": true/false, "what_changed": ["..."], '
            '"why_it_matters": "1-2 sentences on the threat/opportunity for our team and our counter-move", '
            '"confidence": 0.0-1.0}\n\n'
            f"PRIOR:\n{json.dumps(prev_claims, default=str)}\n\n"
            f"CURRENT:\n{json.dumps(curr_claims, default=str)}"
        )
        d = _chat_json(prompt, max_tokens=400)
        if d and "drift_detected" in d:
            d["drift_detected"] = bool(d["drift_detected"])
            d["confidence"] = round(max(0.0, min(1.0, float(d.get("confidence", 0) or 0))), 2)
            d.setdefault("what_changed", [])
            d.setdefault("why_it_matters", "")
            if sim is not None:
                d["semantic_similarity"] = sim
            return d

    # Rule fallback: compare field values literally, backed by the semantic
    # signal (low similarity => meaning shifted even if wording looks similar).
    changed = []
    for k in _CLAIM_FIELDS:
        pv = (prev_claims.get(k) or {}).get("value", "").strip()
        cv = (curr_claims.get(k) or {}).get("value", "").strip()
        if pv and cv and pv != cv:
            changed.append(f"{k.replace('_', ' ')} changed")
    drift = bool(changed)
    if sim is not None and sim < 0.85:
        drift = True
        changed = changed or [f"Messaging meaning shifted (semantic similarity {sim})."]
    out = {"drift_detected": drift,
           "what_changed": changed or ["No material messaging change."],
           "why_it_matters": "", "confidence": 0.6 if sim is not None else 0.5}
    if sim is not None:
        out["semantic_similarity"] = sim
    return out


def generate_battlecard(facts: dict, drug: str, competitor: str) -> dict:
    """
    Turn the 4-module facts into a field-sales battlecard: threat level +
    talking points (competitor move -> why it matters -> rep counter-message).
    Grounded strictly in the provided facts; rule-based fallback if no LLM.
    """
    def _rule() -> dict:
        tps = []
        ma = facts.get("market_access", {})
        if ma.get("tier") or ma.get("list_price"):
            tps.append({
                "category": "Market Access",
                "competitor_move": f"{competitor} {drug}: {ma.get('tier','')} on {ma.get('payer','payer')}; list {ma.get('list_price','')}.",
                "why_it_matters": "Formulary tier + restrictions drive patient out-of-pocket and script pull-through.",
                "rep_counter": "Emphasize our coverage/tier advantage and lower prior-auth burden where applicable.",
            })
        msg = facts.get("messaging", {})
        if msg.get("core_claim") or msg.get("safety_message"):
            tps.append({
                "category": "Messaging",
                "competitor_move": msg.get("core_claim") or "Active patient-affordability messaging.",
                "why_it_matters": "Shapes physician/patient perception and objection set.",
                "rep_counter": "Reframe to our differentiated efficacy/safety profile; pre-empt their savings angle.",
            })
        reg = facts.get("regulatory", {})
        if reg.get("trial_status") or reg.get("approval_or_label_change"):
            tps.append({
                "category": "Regulatory / Pipeline",
                "competitor_move": f"{reg.get('trial_id','')} {reg.get('trial_status','')}; {reg.get('approval_or_label_change','')}".strip("; "),
                "why_it_matters": "Pipeline/label progress signals future indication expansion and timing.",
                "rep_counter": "Anchor on our established evidence today; note their data is not yet practice-changing.",
            })
        hir = facts.get("hiring", {})
        if hir.get("sales") or hir.get("geographic_cluster"):
            tps.append({
                "category": "Field Expansion",
                "competitor_move": f"Hiring push ({hir.get('sales',0)} sales / {hir.get('market_access',0)} access) in {hir.get('geographic_cluster','')}.",
                "why_it_matters": "Signals a regional launch/share-grab — expect increased rep activity.",
                "rep_counter": "Increase call frequency and lock in KOLs in that region before they ramp.",
            })
        # Threat from strongest signal.
        threat = "MEDIUM"
        if reg.get("impact", 0) >= 70 or (ma.get("change_is_real")):
            threat = "HIGH"
        elif not tps:
            threat = "LOW"
        return {"threat_level": threat,
                "headline": f"{competitor}'s {drug}: {len(tps)} active competitive signals.",
                "talking_points": tps,
                "bottom_line": "Monitor formulary + pipeline moves; defend share in expansion regions."}

    if USE_LLM:
        prompt = (
            "You are a pharma field-sales strategist writing a battlecard our reps "
            f"use IN FRONT OF DOCTORS, competing against {competitor}'s '{drug}'. "
            "Use ONLY the facts below — do NOT invent data.\n"
            "RULES:\n"
            "- LEAD with FORMULARY FRICTION: if the competitor drug requires Step "
            "Therapy (ST) or Prior Authorization (PA), make that the #1 talking "
            "point — it's the biggest deal-winner (patient must fail a cheaper "
            "drug first / paperwork burden).\n"
            "- rep_counter must be an EXPLICIT SCRIPT the rep says to the "
            "physician (e.g. \"Doctor, their drug needs step therapy on UHC — "
            "ours is covered first-line, so your patient starts treatment today\"), "
            "NOT a vague summary.\n"
            "- Translate data into the 'so what' (e.g. price drop BUT lost tier -> "
            "pivot messaging from price to coverage).\n"
            'Return ONLY compact JSON: {"threat_level":"HIGH|MEDIUM|LOW", '
            '"headline":"one line", "talking_points":[{"category":"", '
            '"competitor_move":"", "why_it_matters":"", "rep_counter":"the spoken '
            'script"}], "bottom_line":"1-2 sentence recommended field action"}. '
            "Give 3-5 talking points; order by impact (friction first).\n\n"
            f"FACTS:\n{json.dumps(facts, default=str)[:6000]}"
        )
        # REASONING tier (Claude): the rep-facing script + threat call is a
        # high-value synthesis where grounding + instruction-adherence matter.
        d = reason_json(prompt, max_tokens=900)
        if d and d.get("talking_points"):
            tl = str(d.get("threat_level", "MEDIUM")).upper()
            d["threat_level"] = tl if tl in ("HIGH", "MEDIUM", "LOW") else "MEDIUM"
            return d
    return _rule()


def market_access_why(validated_facts: dict, changes: list[str],
                      drug: str) -> str:
    """
    Produce the 'why_it_matters' conclusion ONLY from validated facts + detected
    changes. Kept strictly separate from raw extraction.
    """
    def _rule() -> str:
        if not changes or changes == ["Baseline snapshot established."]:
            return ("Baseline market-access position captured; no prior snapshot "
                    "to compare against yet.")
        bits = []
        joined = " ".join(changes).lower()
        if "list price" in joined:
            bits.append("a list-price move directly shifts payer and gross-to-net economics")
        if "tier" in joined or "restriction" in joined:
            bits.append("a formulary tier/restriction change affects patient access and script volume")
        if "copay" in joined:
            bits.append("a copay-support change alters out-of-pocket cost and adherence")
        if "procurement" in joined or "rfp" in joined:
            bits.append("a procurement/RFP signal indicates a contested contract opportunity")
        body = "; ".join(bits) if bits else "the detected changes may affect access dynamics"
        return f"For {drug}, {body}."

    if USE_LLM:
        prompt = (
            "You are a pharma market-access analyst. Based ONLY on the "
            "validated facts and detected changes below (do not invent "
            f"data), write 2 sentences on why this matters for '{drug}'. "
            "Be specific and enterprise-grade. IMPORTANT: do NOT assume the "
            "direction of any price change (up or down) unless the facts "
            "explicitly say 'reduction' or 'increase' — if unstated, just call "
            "it an 'announced list price change'.\n\n"
            f"VALIDATED_FACTS:\n{json.dumps(validated_facts, default=str)}\n\n"
            f"DETECTED_CHANGES:\n{json.dumps(changes)}"
        )
        txt = _chat(prompt, max_tokens=200)
        if txt and txt.strip():
            return txt.strip()
    return _rule()
