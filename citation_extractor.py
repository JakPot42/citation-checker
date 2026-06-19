"""
Extracts case citations from legal text.

Two-phase approach:
  1. Find citation cores (volume reporter page) with a focused regex.
  2. For each core, scan backward in the text to extract the case name.

This handles case names with internal commas (e.g. "Chevron U.S.A., Inc. v. NRDC").
"""
import re
from dataclasses import dataclass, asdict

# Federal reporter abbreviations (longer first to avoid partial matches)
_REPORTERS = [
    r"F\.4th",
    r"F\.3d",
    r"F\.2d",
    r"F\.\s*Supp\.\s*3d",
    r"F\.\s*Supp\.\s*2d",
    r"F\.\s*Supp\.",
    r"S\.\s*Ct\.",
    r"L\.\s*Ed\.\s*2d",
    r"L\.\s*Ed\.",
    r"U\.S\.",
    r"B\.R\.",
    r"F\.",
]

_REPORTER_GROUP = "(?:" + "|".join(_REPORTERS) + ")"

# Phase 1: citation core — volume, reporter, page, optional pincite, optional (court/year)
_CORE_RE = re.compile(
    r"(\d{1,4})"                           # Volume
    r"\s+"
    r"(" + _REPORTER_GROUP + r")"          # Reporter
    r"\s+"
    r"(\d{1,5})"                           # Page
    r"(?:\s*,\s*\d{1,5})?"                # Optional pincite
    r"(?:\s*\(([^)]{1,80})\))?"           # Optional (Court Year)
)

# Words that signal we've left the case name and entered prose
_PROSE_WORDS = {
    "in", "the", "a", "an", "as", "held", "that", "for", "of", "and",
    "or", "but", "per", "see", "also", "under", "pursuant", "according",
    "following", "based", "noted", "stated", "recognized", "established",
    "provided", "stated", "stated", "requires", "require", "provides",
    "provide", "mandates", "mandate",
}

# Extract parenthetical claim that follows the citation
_CLAIM_RE = re.compile(r"\(([^)]{15,300})\)")

# Detect court/year parentheticals (not substantive claims)
_COURT_YEAR_RE = re.compile(r"^\s*(?:[A-Za-z0-9]+\.?\s+)*\d{4}\s*$")


@dataclass
class Citation:
    case_name: str
    volume: str
    reporter: str
    page: str
    court_year: str | None   # e.g. "9th Cir. 2001" or "1984"
    claim_context: str | None  # parenthetical claim, if any
    raw: str                   # matched citation text

    def citation_string(self) -> str:
        return f"{self.volume} {self.reporter} {self.page}"

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize_reporter(reporter: str) -> str:
    return re.sub(r"\s+", " ", reporter).strip()


def _is_court_year(text: str) -> bool:
    return bool(_COURT_YEAR_RE.match(text))


def _extract_case_name(text: str, core_start: int) -> str:
    """
    Scan backward from the comma before the volume number to extract the case name.

    Strategy: find the last ' v. ' occurrence in the text before the citation core,
    then take the surrounding "FirstParty v. SecondParty" text, stripping any
    leading prose words.
    """
    before = text[:core_start].rstrip()
    if not before.endswith(","):
        return ""
    before = before[:-1]  # strip trailing comma before volume

    # Limit scan range
    if len(before) > 300:
        before = before[-300:]

    # Handle "In re" and "Ex parte" case names (no "v." separator)
    inre_match = re.search(r'\b(In\s+re|Ex\s+parte)\s+\S+(?:\s+\S+){0,5}$', before, re.IGNORECASE)
    if inre_match:
        return inre_match.group(0).strip()

    # Find all "v." positions (legal "versus" separator)
    v_matches = list(re.finditer(r'\bv\.\s+', before))
    if not v_matches:
        return ""

    # Use the last "v." occurrence (closest to the citation core)
    v_match = v_matches[-1]
    v_start = v_match.start()

    # First party: text before "v."
    first_party_raw = before[:v_start].rstrip()
    # Strip leading prose words from the first party
    words = first_party_raw.split()
    start = 0
    for i in range(len(words) - 1, -1, -1):
        w = words[i].rstrip(".,")
        if w.lower() in _PROSE_WORDS:
            start = i + 1
            break
    first_party = " ".join(words[start:]).strip()

    # Second party: text after "v. " (the rest of before)
    second_party = before[v_match.end():].strip()

    if not first_party or not second_party:
        return ""

    name = f"{first_party} v. {second_party}"
    # Normalize internal whitespace (handles line-wrapped case names in briefs)
    return re.sub(r"\s+", " ", name).strip()


def _is_court_year_paren(text: str) -> bool:
    return bool(_COURT_YEAR_RE.match(text))


def extract_citations(text: str) -> list[Citation]:
    """Return all case citations found in text, deduplicated by citation string."""
    citations: list[Citation] = []
    seen: set[str] = set()

    for m in _CORE_RE.finditer(text):
        volume = m.group(1)
        reporter = _normalize_reporter(m.group(2))
        page = m.group(3)
        court_year = m.group(4).strip() if m.group(4) else None

        key = f"{volume} {reporter} {page}"
        if key in seen:
            continue
        seen.add(key)

        case_name = _extract_case_name(text, m.start())
        if not case_name:
            continue  # Skip if we couldn't find a case name

        # Look for a substantive parenthetical claim immediately after this citation
        claim_context = None
        after = text[m.end():]
        claim_match = _CLAIM_RE.match(after.lstrip(" ,;"))
        if claim_match:
            candidate = claim_match.group(1).strip()
            if not _is_court_year_paren(candidate):
                claim_context = candidate

        raw = f"{case_name}, {key}"
        if court_year:
            raw += f" ({court_year})"
        if claim_context:
            raw += f" ({claim_context})"

        citations.append(Citation(
            case_name=case_name,
            volume=volume,
            reporter=reporter,
            page=page,
            court_year=court_year,
            claim_context=claim_context,
            raw=raw,
        ))

    return citations
