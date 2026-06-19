import json
from sqlalchemy.orm import Session

from models import BriefAnalysis
from citation_extractor import extract_citations
from claim_verifier import _DEMO_BRIEF, _DEMO_RESULTS, verify_citation


def load_seed_data(db: Session) -> None:
    if db.query(BriefAnalysis).count() > 0:
        return

    citations = extract_citations(_DEMO_BRIEF)
    results = []
    for i, citation in enumerate(citations):
        r = dict(_DEMO_RESULTS[i]) if i < len(_DEMO_RESULTS) else verify_citation(citation)
        r["citation"] = citation.to_dict()
        results.append(r)

    analysis = BriefAnalysis(
        title="EPA Regulatory Authority Memo",
        raw_text=_DEMO_BRIEF,
        citations_json=json.dumps([c.to_dict() for c in citations]),
        results_json=json.dumps(results),
    )
    db.add(analysis)
    db.commit()
