"""
Claude-based claim verification.

Given a case citation, the user's parenthetical claim, and an opinion text excerpt,
Claude determines whether the claim accurately represents what the court held.

Status values:
  VERIFIED          — case found in CourtListener, no claim to check (or claim supported)
  NOT_FOUND         — case not found in CourtListener
  CLAIM_UNSUPPORTED — case found, but claim doesn't match the opinion
  UNVERIFIABLE      — case found, claim present, but text insufficient to verify
"""
import json
import anthropic

from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, DEMO_MODE
from citation_extractor import Citation
from courtlistener_client import CaseResult, CourtListenerError, search_by_citation, fetch_opinion_text

# Statuses
VERIFIED = "VERIFIED"
NOT_FOUND = "NOT_FOUND"
CLAIM_UNSUPPORTED = "CLAIM_UNSUPPORTED"
UNVERIFIABLE = "UNVERIFIABLE"


class VerificationError(Exception):
    pass


def verify_citation(citation: Citation) -> dict:
    """
    Verify one citation. Returns a result dict with keys:
      status, case_name, court, date_filed, url, claim_check, explanation
    """
    if DEMO_MODE:
        return _demo_result(citation)

    # 1. Search CourtListener
    try:
        case = search_by_citation(citation.volume, citation.reporter, citation.page)
    except CourtListenerError as exc:
        return _error_result(citation, str(exc))

    if case is None:
        return {
            "citation": citation.to_dict(),
            "status": NOT_FOUND,
            "case_name": None,
            "court": None,
            "date_filed": None,
            "url": None,
            "claim_check": None,
            "explanation": f"No case matching {citation.citation_string()} was found in CourtListener.",
        }

    # 2. If no parenthetical claim, case existence is enough
    if not citation.claim_context:
        return {
            "citation": citation.to_dict(),
            "status": VERIFIED,
            "case_name": case.case_name,
            "court": case.court,
            "date_filed": case.date_filed,
            "url": case.url,
            "claim_check": None,
            "explanation": f"Case found in CourtListener. No parenthetical claim to verify.",
        }

    # 3. Fetch opinion text to check the claim
    opinion_text = None
    if case.opinion_id:
        try:
            opinion_text = fetch_opinion_text(case.opinion_id)
        except CourtListenerError:
            pass  # Fall through to UNVERIFIABLE

    if not opinion_text:
        return {
            "citation": citation.to_dict(),
            "status": UNVERIFIABLE,
            "case_name": case.case_name,
            "court": case.court,
            "date_filed": case.date_filed,
            "url": case.url,
            "claim_check": None,
            "explanation": "Case found in CourtListener, but opinion text was not available to verify the parenthetical claim.",
        }

    # 4. Claude checks the claim
    check = _claude_check_claim(citation, case, opinion_text)
    status = VERIFIED if check["verdict"] in ("SUPPORTED", "INSUFFICIENT") else CLAIM_UNSUPPORTED
    if check["verdict"] == "INSUFFICIENT":
        status = UNVERIFIABLE

    return {
        "citation": citation.to_dict(),
        "status": status,
        "case_name": case.case_name,
        "court": case.court,
        "date_filed": case.date_filed,
        "url": case.url,
        "claim_check": check["verdict"],
        "explanation": check["explanation"],
    }


def _claude_check_claim(citation: Citation, case: CaseResult, opinion_text: str) -> dict:
    system = (
        "You are a legal research assistant verifying whether a legal case actually supports "
        "a specific claim it is cited for. Be precise and conservative — if the text doesn't "
        "clearly support the claim, say INSUFFICIENT or UNSUPPORTED. Never hallucinate."
    )
    user = (
        f"Case: {case.case_name} ({citation.citation_string()})\n"
        f"The brief cites this case for: \"{citation.claim_context}\"\n\n"
        f"Opinion text excerpt:\n{opinion_text}\n\n"
        "Does the opinion text support this claim? Respond ONLY with valid JSON:\n"
        '{"verdict": "SUPPORTED" | "UNSUPPORTED" | "INSUFFICIENT", "explanation": "<one sentence>"}'
    )

    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        msg = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=200,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        raw = msg.content[0].text.strip()
        # Extract JSON even if wrapped in markdown
        import re
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        return {"verdict": "INSUFFICIENT", "explanation": "Could not parse Claude's response."}
    except Exception as exc:
        raise VerificationError(f"Claude claim check failed: {exc}") from exc


# ─── Demo data ─────────────────────────────────────────────────────────────

_DEMO_BRIEF = """MEMORANDUM

TO:   Senior Partner
FROM: Associate Attorney
RE:   EPA Regulatory Authority and Evidentiary Standards

I.  STANDARD OF REVIEW FOR AGENCY INTERPRETATIONS

Under Loper Bright Enterprises v. Raimondo, 603 U.S. 369 (2024) (holding that
courts must exercise their independent judgment in deciding whether an agency
has acted within its statutory authority, and may not defer to an agency's
interpretation simply because a statute is ambiguous), the court will decide
the best reading of "stationary source" itself rather than deferring to the EPA.

II.  RECENT CIRCUIT AUTHORITY

The D.C. Circuit recently clarified the scope of this authority in Environmental
Defense Alliance v. EPA, 892 F.3d 244 (D.C. Cir. 2019) (holding that the EPA's
cost-benefit analysis methodology satisfies the requirements of the Clean Air Act).

III.  ADMISSIBILITY OF SCIENTIFIC EVIDENCE

Expert testimony must satisfy the requirements of Daubert v. Merrell Dow
Pharmaceuticals, Inc., 509 U.S. 579 (1993) (holding that the Federal Rules of
Evidence superseded the Frye general acceptance standard for scientific evidence).

IV.  NOTICE-AND-COMMENT REQUIREMENTS

As the Supreme Court held in Brown v. Board of Education, 347 U.S. 483 (1954)
(holding that the Administrative Procedure Act requires agencies to conduct
notice-and-comment rulemaking for all substantive rules), the EPA's failure to
seek public comment renders the rule procedurally defective.
"""

_DEMO_RESULTS = [
    {
        "status": VERIFIED,
        "case_name": "Loper Bright Enterprises v. Raimondo",
        "court": "scotus",
        "date_filed": "2024-06-28",
        "url": "https://www.courtlistener.com/opinion/9986254/loper-bright-enterprises-v-raimondo/",
        "claim_check": "SUPPORTED",
        "explanation": "Loper Bright held that courts must use their own independent judgment on whether an agency acted within its statutory authority, and overruled Chevron deference. The claim accurately describes the holding. This check does not cover later history: whether a case has since been overruled or limited is not verified here.",
    },
    {
        "status": NOT_FOUND,
        "case_name": None,
        "court": None,
        "date_filed": None,
        "url": None,
        "claim_check": None,
        "explanation": "No case matching 892 F.3d 244 was found in CourtListener. This citation appears to be fabricated.",
    },
    {
        "status": VERIFIED,
        "case_name": "Daubert v. Merrell Dow Pharmaceuticals, Inc.",
        "court": "scotus",
        "date_filed": "1993-06-28",
        "url": "https://www.courtlistener.com/opinion/112903/daubert-v-merrell-dow-pharmaceuticals-inc/",
        "claim_check": "SUPPORTED",
        "explanation": "Daubert held that Federal Rule of Evidence 702 superseded the Frye test, requiring judges to act as gatekeepers for scientific evidence — the claim is accurate.",
    },
    {
        "status": CLAIM_UNSUPPORTED,
        "case_name": "Brown v. Board of Education",
        "court": "scotus",
        "date_filed": "1954-05-17",
        "url": "https://www.courtlistener.com/opinion/105264/brown-v-board-of-education/",
        "claim_check": "UNSUPPORTED",
        "explanation": "Brown v. Board of Education held that racial segregation in public schools is unconstitutional under the Equal Protection Clause. It has nothing to do with the Administrative Procedure Act or notice-and-comment rulemaking.",
    },
]


def _demo_result(citation: Citation) -> dict:
    """Return pre-baked demo result matched by citation string."""
    key = citation.citation_string()
    mapping = {
        "603 U.S. 369": 0,
        "892 F.3d 244": 1,
        "509 U.S. 579": 2,
        "347 U.S. 483": 3,
    }
    idx = mapping.get(key)
    if idx is not None:
        r = dict(_DEMO_RESULTS[idx])
        r["citation"] = citation.to_dict()
        return r
    # Unknown citation in demo mode — treat as not found
    return {
        "citation": citation.to_dict(),
        "status": NOT_FOUND,
        "case_name": None,
        "court": None,
        "date_filed": None,
        "url": None,
        "claim_check": None,
        "explanation": f"No case matching {citation.citation_string()} was found in CourtListener.",
    }


def _error_result(citation: Citation, message: str) -> dict:
    return {
        "citation": citation.to_dict(),
        "status": UNVERIFIABLE,
        "case_name": None,
        "court": None,
        "date_filed": None,
        "url": None,
        "claim_check": None,
        "explanation": f"CourtListener lookup failed: {message}",
    }
