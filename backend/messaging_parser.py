"""
messaging_parser.py
Turn raw page text into the messaging fields we care about.
Heuristic (sentence + keyword) extraction — no LLM needed here; the LLM is
only used later for sentiment/confidence.
"""

import re


def _clean(text: str) -> str:
    text = text or ""
    # Drop trademark / mojibake artifacts so text reads cleanly.
    text = text.replace("�", "").replace("®", "").replace("™", "").replace("®", "")
    # Remove SMS opt-in junk: "Text BEGIN to 21848", "aText BEGIN to 21848".
    text = re.sub(r"\b[a-z]?Text\s+[A-Z]+\s+to\s+\d{3,}", "", text, flags=re.I)
    text = re.sub(r"\bText\s+\w+\s+to\s+\d{4,}", "", text, flags=re.I)
    # Strip a lone footnote letter glued to a unit, e.g. "/monthc" -> "/month".
    text = re.sub(r"(/month|supply|prescription)[a-z](?![a-z])", r"\1", text, flags=re.I)
    # Drop dangling superscript footnote letters after a period: ".a " / ".b "
    text = re.sub(r"(?<=[.;])\s*[a-z]\b", "", text)
    # Drop a leading footnote letter glued to a capitalized word: "ePatients"
    # -> "Patients", "dPatients" -> "Patients".
    text = re.sub(r"(?:^|(?<=\s))[a-z](?=[A-Z][a-z])", "", text)
    return re.sub(r"\s+", " ", text).strip()


# Lines that are navigation / boilerplate, not real messaging.
_NAV_MARKERS = (
    "prescribing information", "skip to", "en español", "en espanol",
    "log in", "sign in", "menu", "home", "products", "support for health",
    "cookie", "privacy", "terms of use", "site map", "follow us",
)


def _strip_markdown(text: str) -> str:
    """Remove markdown images/links/urls so only prose remains."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)      # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)   # links -> link text
    text = re.sub(r"https?://\S+", " ", text)               # bare urls
    text = re.sub(r"[#*>`|]+", " ", text)                   # md formatting chars
    return text


def _is_nav(unit: str) -> bool:
    low = unit.lower()
    if any(m in low for m in _NAV_MARKERS):
        return True
    # Lots of ® / bullets => it's a product/nav list, not a message.
    if unit.count("®") >= 2:
        return True
    return False


def _sentences(text: str) -> list[str]:
    """Split into clean prose sentences, dropping nav/boilerplate."""
    stripped = _strip_markdown(text or "")
    units: list[str] = []
    for line in stripped.split("\n"):
        line = line.strip()
        if not line:
            continue
        for s in re.split(r"(?<=[.!?])\s+", line):
            s = _clean(s)
            if 15 < len(s) < 320 and not _is_nav(s):
                units.append(s)
    return units


# Known competing GLP-1 / diabetes-obesity brands. Used to reject sentences
# that talk about a DIFFERENT drug, so e.g. an Ozempic card never shows
# Wegovy / Rybelsus / Mounjaro text.
KNOWN_DRUGS = ["ozempic", "wegovy", "rybelsus", "mounjaro", "zepbound",
               "trulicity", "saxenda", "victoza"]


def competitor_drugs(drug: str | None) -> list[str]:
    """Every known brand except the target drug."""
    d = (drug or "").lower()
    return [x for x in KNOWN_DRUGS if x != d]


def _first_matching(
    text: str,
    keywords: list[str],
    joiner: str = " ",
    drug: str | None = None,
    require_drug: bool = False,
    exclude: list[str] | None = None,
) -> str | None:
    """
    Return up to two sentences that mention any of the keywords.

    Drug-awareness (so an Ozempic card never picks up Wegovy/Rybelsus text):
      * exclude       -> drop ANY sentence mentioning a competing-drug name.
      * require_drug  -> ONLY accept sentences that mention `drug`.
      * otherwise     -> PREFER drug-specific sentences, fall back to keyword
                         matches that don't name a competitor.
    """
    dlow = (drug or "").lower()
    exclude = [e.lower() for e in (exclude or [])]
    preferred, fallback = [], []
    for s in _sentences(text):
        low = s.lower()
        if not any(k in low for k in keywords):
            continue
        if exclude and any(x in low for x in exclude):
            continue  # mentions a competing drug -> contamination, skip
        if dlow and dlow in low:
            preferred.append(s)
        else:
            fallback.append(s)
        if len(preferred) >= 2:
            break

    chosen = preferred if preferred else ([] if require_drug else fallback)
    return joiner.join(chosen[:2]) if chosen else None


def _find_date(text: str) -> str | None:
    months = (
        "January|February|March|April|May|June|July|August|September|October|"
        "November|December"
    )
    m = re.search(rf"(?:{months})\s+\d{{1,2}},\s+\d{{4}}", text)
    return m.group(0) if m else None


def parse_savings(text: str, drug: str | None = None) -> dict:
    """Savings-offer / product page -> claim, savings, access (drug-aware)."""
    excl = competitor_drugs(drug)
    return {
        "claim_text": _first_matching(
            text, ["save", "savings", "pay as little", "afford", "less"],
            drug=drug, exclude=excl,
        ),
        "savings_text": _first_matching(
            text,
            ["pay as little", "as little as", "maximum savings", "max savings",
             "month supply", "savings card", "$"],
            drug=drug, exclude=excl,
        ),
        "access_text": _first_matching(
            text,
            ["delivery", "deliver", "pharmacy", "coverage", "insurance",
             "support", "access", "enroll", "sign up"],
            drug=drug, exclude=excl,
        ),
    }


_SAFETY_START = ("serious side effect", "important safety", "do not use",
                 "boxed warning", "warning:")
_SAFETY_CONT = ("thyroid", "tumor", "cancer", "medullary", "mtc", "men 2",
                "do not use", "allergic", "pancreatitis", "symptom",
                "stop using", "call your", "gallbladder", "kidney",
                "low blood sugar", "personal or family history")


def _safety_block(text: str, exclude: list[str]) -> str | None:
    """
    Build a fuller safety statement by gathering the safety-relevant lines
    (trigger sentence + side-effect items), which the page renders as separate
    bullets that aren't always contiguous. Skips competing-drug mentions.
    """
    excl = [e.lower() for e in exclude]
    out: list[str] = []
    seen: set[str] = set()
    for u in _sentences(text):
        low = u.lower()
        if any(x in low for x in excl):
            continue
        if any(t in low for t in (_SAFETY_START + _SAFETY_CONT)):
            key = u.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(u)
        if len(" ".join(out)) > 360:
            break
    return _clean(" ".join(out)) if out else None


def parse_prescribing(text: str, drug: str | None = None) -> dict:
    """List-price / prescribing page -> drug-specific safety language."""
    excl = competitor_drugs(drug)
    safety = _safety_block(text, excl) or _first_matching(
        text,
        ["thyroid", "medullary", "mtc", "do not use", "serious side effects",
         "tumor", "tell your healthcare", "important safety"],
        drug=drug, exclude=excl,
    )
    return {
        "safety_text": safety,
        "claim_text": _first_matching(
            text, ["list price", "most patients", "pay far less", "afford"],
            drug=drug, exclude=excl,
        ),
    }


def parse_press(text: str, drug: str | None = None,
                require_drug: bool = True) -> dict:
    """
    Newsroom / press page -> announcement text + date.
    require_drug=True keeps only announcements about THIS drug, and competing
    brands are excluded so an Ozempic card never shows Wegovy/Rybelsus text.
    """
    return {
        "launch_or_announcement_text": _first_matching(
            text,
            ["announce", "announces", "announced", "launch", "reduction",
             "lower", "list price", "effective", "expands", "approval",
             "savings", "access"],
            drug=drug,
            require_drug=require_drug,
            exclude=competitor_drugs(drug),
        ),
        "publish_date": _find_date(text),
    }
