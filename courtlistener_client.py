"""
CourtListener REST API client.

Free API — no key required for search. Rate limit: 5000 req/day anonymous.
Docs: https://www.courtlistener.com/help/api/rest/
"""
import httpx
from dataclasses import dataclass

from config import COURTLISTENER_API, COURTLISTENER_BASE, COURTLISTENER_TIMEOUT


class CourtListenerError(Exception):
    pass


@dataclass
class CaseResult:
    case_name: str
    citation: str          # e.g. "467 U.S. 837"
    court: str
    date_filed: str
    url: str               # full URL on courtlistener.com
    opinion_id: int | None
    opinion_text: str | None  # first OPINION_TEXT_LIMIT chars, if fetched


def search_by_citation(volume: str, reporter: str, page: str) -> CaseResult | None:
    """Search CourtListener for a case by citation. Returns None if not found."""
    citation_str = f"{volume} {reporter} {page}"
    # Normalize reporter for URL (remove extra spaces)
    query = citation_str.replace(" ", "+")

    try:
        resp = httpx.get(
            f"{COURTLISTENER_API}/search/",
            params={"type": "o", "q": f'"{citation_str}"', "stat_Precedential": "on"},
            timeout=COURTLISTENER_TIMEOUT,
            headers={"User-Agent": "citation-checker-portfolio/1.0"},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise CourtListenerError(f"CourtListener search failed: {exc}") from exc

    results = data.get("results", [])
    if not results:
        return None

    hit = results[0]
    citations = hit.get("citation", [])
    matched_citation = citation_str
    for c in citations:
        if _citations_match(c, volume, reporter, page):
            matched_citation = c
            break

    opinion_id = None
    opinions = hit.get("opinions", [])
    if opinions:
        opinion_id = opinions[0].get("id")

    cluster_id = hit.get("cluster_id") or hit.get("id")
    slug = hit.get("slug", "")
    url = f"{COURTLISTENER_BASE}/opinion/{cluster_id}/{slug}/" if cluster_id else COURTLISTENER_BASE

    return CaseResult(
        case_name=hit.get("caseName") or hit.get("case_name", ""),
        citation=matched_citation,
        court=hit.get("court", ""),
        date_filed=hit.get("dateFiled") or hit.get("date_filed", ""),
        url=url,
        opinion_id=opinion_id,
        opinion_text=None,
    )


def fetch_opinion_text(opinion_id: int, limit: int = 4000) -> str | None:
    """Fetch the plain text of an opinion by its CourtListener opinion ID."""
    try:
        resp = httpx.get(
            f"{COURTLISTENER_API}/opinions/{opinion_id}/",
            timeout=COURTLISTENER_TIMEOUT,
            headers={"User-Agent": "citation-checker-portfolio/1.0"},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise CourtListenerError(f"Opinion fetch failed: {exc}") from exc

    text = data.get("plain_text", "") or data.get("html_with_citations", "") or ""
    # Strip HTML tags if present
    import re
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] if text else None


def _citations_match(cl_citation: str, volume: str, reporter: str, page: str) -> bool:
    """Check if a CourtListener citation string matches our parsed fields."""
    import re
    reporter_clean = re.sub(r"\s+", " ", reporter).strip()
    target = f"{volume} {reporter_clean} {page}"
    return target.lower() in cl_citation.lower() or cl_citation.lower() in target.lower()
