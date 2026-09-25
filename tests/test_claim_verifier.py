import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from unittest.mock import patch, MagicMock

from citation_extractor import extract_citations, Citation
from claim_verifier import (
    verify_citation, _demo_result, _error_result,
    VERIFIED, NOT_FOUND, CLAIM_UNSUPPORTED, UNVERIFIABLE,
)


def _make_citation(volume="467", reporter="U.S.", page="837",
                   case_name="Chevron v. NRDC", court_year="1984",
                   claim_context=None) -> Citation:
    return Citation(
        case_name=case_name,
        volume=volume,
        reporter=reporter,
        page=page,
        court_year=court_year,
        claim_context=claim_context,
        raw=f"{case_name}, {volume} {reporter} {page}",
    )


# ─── Demo mode results ──────────────────────────────────────────────────────

def test_demo_loper_bright_verified():
    cit = _make_citation(volume="603", reporter="U.S.", page="369")
    result = _demo_result(cit)
    assert result["status"] == VERIFIED


def test_demo_fake_not_found():
    cit = _make_citation(volume="892", reporter="F.3d", page="244")
    result = _demo_result(cit)
    assert result["status"] == NOT_FOUND


def test_demo_daubert_verified():
    cit = _make_citation(volume="509", reporter="U.S.", page="579")
    result = _demo_result(cit)
    assert result["status"] == VERIFIED


def test_demo_brown_claim_unsupported():
    cit = _make_citation(volume="347", reporter="U.S.", page="483")
    result = _demo_result(cit)
    assert result["status"] == CLAIM_UNSUPPORTED


def test_demo_result_has_required_keys():
    cit = _make_citation(volume="467", reporter="U.S.", page="837")
    result = _demo_result(cit)
    for key in ("status", "case_name", "explanation", "citation"):
        assert key in result


def test_demo_result_includes_citation_dict():
    cit = _make_citation(volume="467", reporter="U.S.", page="837")
    result = _demo_result(cit)
    assert result["citation"]["volume"] == "467"
    assert result["citation"]["reporter"] == "U.S."


def test_demo_unknown_citation_not_found():
    cit = _make_citation(volume="999", reporter="F.3d", page="999")
    result = _demo_result(cit)
    assert result["status"] == NOT_FOUND


def test_demo_explanation_is_nonempty():
    cit = _make_citation(volume="347", reporter="U.S.", page="483")
    result = _demo_result(cit)
    assert result["explanation"]
    assert len(result["explanation"]) > 10


def test_demo_brown_explanation_mentions_segregation():
    cit = _make_citation(volume="347", reporter="U.S.", page="483")
    result = _demo_result(cit)
    assert "segregation" in result["explanation"].lower() or "equal protection" in result["explanation"].lower()


def test_demo_fake_explanation_mentions_hallucination():
    cit = _make_citation(volume="892", reporter="F.3d", page="244")
    result = _demo_result(cit)
    # Should say something about not being found / fabricated
    assert "found" in result["explanation"].lower() or "fabricated" in result["explanation"].lower()


def test_error_result_unverifiable():
    cit = _make_citation()
    result = _error_result(cit, "timeout")
    assert result["status"] == UNVERIFIABLE
    assert "timeout" in result["explanation"]


# ─── verify_citation in DEMO_MODE ──────────────────────────────────────────

def test_verify_citation_demo_mode_loper_bright():
    cit = _make_citation(volume="603", reporter="U.S.", page="369")
    with patch("claim_verifier.DEMO_MODE", True):
        result = verify_citation(cit)
    assert result["status"] == VERIFIED


def test_verify_citation_demo_mode_fake():
    cit = _make_citation(volume="892", reporter="F.3d", page="244")
    with patch("claim_verifier.DEMO_MODE", True):
        result = verify_citation(cit)
    assert result["status"] == NOT_FOUND


# ─── verify_citation in live mode (mocked CourtListener) ───────────────────

def _mock_case():
    from courtlistener_client import CaseResult
    return CaseResult(
        case_name="Chevron U.S.A., Inc. v. NRDC",
        citation="467 U.S. 837",
        court="scotus",
        date_filed="1984-06-25",
        url="https://www.courtlistener.com/opinion/111170/",
        opinion_id=111170,
        opinion_text=None,
    )


def test_verify_live_found_no_claim():
    cit = _make_citation(claim_context=None)
    with patch("claim_verifier.DEMO_MODE", False), \
         patch("claim_verifier.search_by_citation", return_value=_mock_case()):
        result = verify_citation(cit)
    assert result["status"] == VERIFIED
    assert result["case_name"] == "Chevron U.S.A., Inc. v. NRDC"


def test_verify_live_not_found():
    cit = _make_citation(volume="999", reporter="F.3d", page="999")
    with patch("claim_verifier.DEMO_MODE", False), \
         patch("claim_verifier.search_by_citation", return_value=None):
        result = verify_citation(cit)
    assert result["status"] == NOT_FOUND


def test_verify_live_claim_no_opinion_text():
    cit = _make_citation(claim_context="holding that courts must defer to agencies")
    mock = _mock_case()
    mock.opinion_id = 111170
    with patch("claim_verifier.DEMO_MODE", False), \
         patch("claim_verifier.search_by_citation", return_value=mock), \
         patch("claim_verifier.fetch_opinion_text", return_value=None):
        result = verify_citation(cit)
    assert result["status"] == UNVERIFIABLE


def test_verify_live_claim_supported():
    cit = _make_citation(claim_context="courts must defer to agency interpretations")
    mock = _mock_case()
    opinion = "The Court held that when a statute is ambiguous, courts must defer to the agency's reasonable interpretation."
    with patch("claim_verifier.DEMO_MODE", False), \
         patch("claim_verifier.search_by_citation", return_value=mock), \
         patch("claim_verifier.fetch_opinion_text", return_value=opinion), \
         patch("claim_verifier._claude_check_claim", return_value={"verdict": "SUPPORTED", "explanation": "Accurate."}):
        result = verify_citation(cit)
    assert result["status"] == VERIFIED


def test_verify_live_claim_unsupported():
    cit = _make_citation(
        volume="347", reporter="U.S.", page="483",
        case_name="Brown v. Board of Education",
        claim_context="holding that the APA requires notice-and-comment"
    )
    from courtlistener_client import CaseResult
    mock = CaseResult(
        case_name="Brown v. Board of Education",
        citation="347 U.S. 483",
        court="scotus",
        date_filed="1954-05-17",
        url="https://www.courtlistener.com/opinion/105264/",
        opinion_id=105264,
        opinion_text=None,
    )
    opinion = "Racial segregation in public schools is unconstitutional under the Equal Protection Clause."
    with patch("claim_verifier.DEMO_MODE", False), \
         patch("claim_verifier.search_by_citation", return_value=mock), \
         patch("claim_verifier.fetch_opinion_text", return_value=opinion), \
         patch("claim_verifier._claude_check_claim", return_value={"verdict": "UNSUPPORTED", "explanation": "Wrong."}):
        result = verify_citation(cit)
    assert result["status"] == CLAIM_UNSUPPORTED


# ─── Full demo brief pipeline ───────────────────────────────────────────────

def test_full_demo_brief_extracts_4_citations():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    assert len(cits) == 4


def test_full_demo_brief_has_one_not_found():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    results = []
    for cit in cits:
        with patch("claim_verifier.DEMO_MODE", True):
            results.append(verify_citation(cit))
    not_found = [r for r in results if r["status"] == NOT_FOUND]
    assert len(not_found) == 1


def test_full_demo_brief_has_one_claim_unsupported():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    results = []
    for cit in cits:
        with patch("claim_verifier.DEMO_MODE", True):
            results.append(verify_citation(cit))
    unsupported = [r for r in results if r["status"] == CLAIM_UNSUPPORTED]
    assert len(unsupported) == 1


def test_full_demo_brief_has_two_verified():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    results = []
    for cit in cits:
        with patch("claim_verifier.DEMO_MODE", True):
            results.append(verify_citation(cit))
    verified = [r for r in results if r["status"] == VERIFIED]
    assert len(verified) == 2
