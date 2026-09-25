import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from citation_extractor import extract_citations, Citation


# ─── Single citation extraction ────────────────────────────────────────────

def test_basic_us_reporter():
    cits = extract_citations("Brown v. Board of Education, 347 U.S. 483 (1954)")
    assert len(cits) == 1
    c = cits[0]
    assert c.case_name == "Brown v. Board of Education"
    assert c.volume == "347"
    assert c.reporter == "U.S."
    assert c.page == "483"
    assert c.court_year == "1954"


def test_basic_f3d_reporter():
    cits = extract_citations("Smith v. Jones, 123 F.3d 456 (9th Cir. 2001)")
    assert len(cits) == 1
    c = cits[0]
    assert c.volume == "123"
    assert c.reporter == "F.3d"
    assert c.page == "456"
    assert c.court_year == "9th Cir. 2001"


def test_f2d_reporter():
    cits = extract_citations("Doe v. Roe, 89 F.2d 123 (2d Cir. 1990)")
    assert len(cits) == 1
    assert cits[0].reporter == "F.2d"


def test_f4th_reporter():
    cits = extract_citations("Alpha v. Beta, 12 F.4th 345 (4th Cir. 2022)")
    assert len(cits) == 1
    assert cits[0].reporter == "F.4th"


def test_f_supp_reporter():
    cits = extract_citations("Corp v. Agency, 456 F. Supp. 789 (D. Del. 2010)")
    assert len(cits) == 1
    assert "Supp" in cits[0].reporter


def test_f_supp_2d_reporter():
    cits = extract_citations("In re Smith, 789 F. Supp. 2d 123 (S.D.N.Y. 2015)")
    assert len(cits) == 1
    assert "2d" in cits[0].reporter


def test_f_supp_3d_reporter():
    cits = extract_citations("Corp v. USA, 100 F. Supp. 3d 200 (D. Mass. 2020)")
    assert len(cits) == 1
    assert "3d" in cits[0].reporter


def test_s_ct_reporter():
    cits = extract_citations("Roe v. Wade, 410 U.S. 113 (1973)")
    assert len(cits) == 1
    assert cits[0].reporter == "U.S."


def test_chevron_citation():
    text = "Chevron U.S.A., Inc. v. Natural Resources Defense Council, 467 U.S. 837 (1984)"
    cits = extract_citations(text)
    assert len(cits) == 1
    assert cits[0].volume == "467"
    assert cits[0].page == "837"


def test_daubert_citation():
    text = "Daubert v. Merrell Dow Pharmaceuticals, Inc., 509 U.S. 579 (1993)"
    cits = extract_citations(text)
    assert len(cits) == 1
    assert cits[0].volume == "509"
    assert cits[0].page == "579"


def test_citation_string_method():
    cits = extract_citations("Brown v. Board, 347 U.S. 483 (1954)")
    assert cits[0].citation_string() == "347 U.S. 483"


def test_to_dict_has_required_keys():
    cits = extract_citations("Alpha v. Beta, 12 F.3d 345 (2022)")
    d = cits[0].to_dict()
    for key in ("case_name", "volume", "reporter", "page", "court_year", "claim_context", "raw"):
        assert key in d


# ─── Parenthetical claim extraction ────────────────────────────────────────

def test_claim_context_extracted():
    text = (
        "Chevron U.S.A., Inc. v. NRDC, 467 U.S. 837 (1984) "
        "(holding that courts must defer to agency interpretations)"
    )
    cits = extract_citations(text)
    assert len(cits) == 1
    assert cits[0].claim_context is not None
    assert "defer" in cits[0].claim_context


def test_no_claim_context_when_absent():
    text = "Brown v. Board of Education, 347 U.S. 483 (1954)"
    cits = extract_citations(text)
    assert cits[0].claim_context is None


def test_court_year_not_treated_as_claim():
    text = "Alpha v. Beta, 12 F.3d 345 (9th Cir. 2001)"
    cits = extract_citations(text)
    # The (9th Cir. 2001) is court/year, not a substantive claim
    assert cits[0].claim_context is None


# ─── Multi-citation extraction ──────────────────────────────────────────────

def test_multiple_citations_in_brief():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    assert len(cits) == 4


def test_demo_brief_has_loper_bright():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    citation_strings = [c.citation_string() for c in cits]
    assert "603 U.S. 369" in citation_strings


def test_demo_brief_does_not_cite_overruled_chevron():
    # The tool checks existence and claim accuracy, not later history. The demo
    # must not present Chevron (overruled by Loper Bright, 2024) as a clean pass.
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    citation_strings = [c.citation_string() for c in cits]
    assert "467 U.S. 837" not in citation_strings


def test_demo_brief_has_fake_citation():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    citation_strings = [c.citation_string() for c in cits]
    assert "892 F.3d 244" in citation_strings


def test_demo_brief_has_daubert():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    citation_strings = [c.citation_string() for c in cits]
    assert "509 U.S. 579" in citation_strings


def test_demo_brief_has_brown():
    from claim_verifier import _DEMO_BRIEF
    cits = extract_citations(_DEMO_BRIEF)
    citation_strings = [c.citation_string() for c in cits]
    assert "347 U.S. 483" in citation_strings


# ─── Edge cases ─────────────────────────────────────────────────────────────

def test_empty_text_returns_empty():
    assert extract_citations("") == []


def test_no_citations_returns_empty():
    assert extract_citations("This is a legal brief with no citations at all.") == []


def test_deduplication():
    text = (
        "Brown v. Board, 347 U.S. 483 (1954). See also "
        "Brown v. Board, 347 U.S. 483 (1954)."
    )
    cits = extract_citations(text)
    assert len(cits) == 1


def test_pincite_ignored():
    text = "Smith v. Jones, 123 F.3d 456, 460 (9th Cir. 2001)"
    cits = extract_citations(text)
    assert len(cits) == 1
    assert cits[0].page == "456"


def test_prose_stripped_from_case_name():
    text = "As the Supreme Court held in Brown v. Board of Education, 347 U.S. 483 (1954)"
    cits = extract_citations(text)
    assert len(cits) == 1
    assert cits[0].case_name == "Brown v. Board of Education"
    assert "Supreme Court" not in cits[0].case_name


def test_established_in_stripped():
    text = "established in Chevron v. NRDC, 467 U.S. 837 (1984)"
    cits = extract_citations(text)
    if cits:
        assert "established" not in cits[0].case_name
