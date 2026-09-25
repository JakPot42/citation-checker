# Citation Hallucination Checker

**Verifies every case citation in a legal brief against CourtListener's database.**

Lawyers have been sanctioned multiple times for filing AI-generated briefs with hallucinated case citations — real citations to cases that don't exist, or citations to real cases that don't say what the brief claims. This tool catches both.

**Live demo:** https://citation-checker-9d3a.onrender.com

---

## What it checks

For every case citation in a brief or memo:

| Check | Status | Meaning |
|---|---|---|
| Case exists in CourtListener | **VERIFIED** | Citation is real |
| Case not found anywhere | **NOT FOUND** | Likely hallucinated |
| Case exists, parenthetical claim doesn't match | **CLAIM UNSUPPORTED** | Misrepresented holding |
| Case exists, can't verify claim from available text | **UNVERIFIABLE** | Manual review needed |

## How it works

```
Legal brief text
    │
    ▼ Regex extraction
Case citations (case name, volume, reporter, page, parenthetical claim)
    │
    ▼ CourtListener API
Case exists? + opinion text
    │
    ▼ Claude (claim check only)
Does the opinion say what the brief claims it says?
    │
    ▼ Structured report
VERIFIED / NOT FOUND / CLAIM UNSUPPORTED per citation
```

**Pattern: CourtListener verifies existence — Claude checks claims.** The existence determination is purely deterministic (the API either returns a result or it doesn't). Claude is only invoked when there's a parenthetical claim to verify against the opinion text.

## Demo

The pre-loaded demo memo cites four cases:

| Case | Citation | Result |
|---|---|---|
| Loper Bright Enterprises v. Raimondo | 603 U.S. 369 | VERIFIED — claim accurate |
| Environmental Defense Alliance v. EPA | 892 F.3d 244 | NOT FOUND — fabricated case |
| Daubert v. Merrell Dow | 509 U.S. 579 | VERIFIED — claim accurate |
| Brown v. Board of Education | 347 U.S. 483 | CLAIM UNSUPPORTED — real case, wrong holding cited |

The Brown v. Board citation is the hardest to catch: the case is real and the citation is correct, but the brief claims it established APA notice-and-comment requirements — which it has nothing to do with.

## Architecture

- **FastAPI** + Jinja2 for the web app
- **CourtListener** free REST API (no key required) for case lookup
- **Claude Haiku** for parenthetical claim verification against opinion text
- **SQLAlchemy** + SQLite for analysis storage
- **Render** for deployment

## Running locally

```bash
git clone https://github.com/JakPot42/citation-checker
cd citation-checker
pip install -r requirements.txt

# Demo mode (no API key needed)
DEMO_MODE=True uvicorn main:app --reload

# Live mode (hits real CourtListener API + Claude for claim checks)
DEMO_MODE=False ANTHROPIC_API_KEY=sk-ant-... uvicorn main:app --reload
```

## Running tests

```bash
pytest tests/ -v
```

~35 tests covering citation extraction (regex patterns, edge cases, deduplication, claim extraction), claim verification logic (all status types, mocked CourtListener), and the full demo brief pipeline.

## Honest limitations

- **It does not check whether a case is still good law.** VERIFIED means the case exists and, where the brief makes a claim about it, that the claim matches what the case says. It does not mean the case is still binding. The tool never looks at later history, so a case that has been overruled, reversed, or limited can still come back VERIFIED. Example: *Chevron U.S.A., Inc. v. NRDC*, 467 U.S. 837 (1984) exists and a brief can describe its holding accurately, but *Loper Bright Enterprises v. Raimondo*, 603 U.S. 369 (2024) overruled it. This tool would mark a Chevron citation VERIFIED. Checking whether a case is still good law needs a citator such as Shepard's or KeyCite.
- **Federal reporters only.** State court reporters are not currently extracted.
- **CourtListener coverage.** Not every published case is in CourtListener, especially older or state court cases. A `NOT FOUND` result in DEMO_MODE=False means the case wasn't found — not necessarily that it's hallucinated.
- **Claim verification is hard.** Whether a case "holds" something depends on context, jurisdiction, and legal interpretation. Claude's claim check is a heuristic, not a legal opinion.
- **Not a citation formatter.** This tool does not check Bluebook format compliance.
- **Not legal advice.** Use trained legal researchers for document review before filing.

---

*Part of a defense and legal-tech portfolio.*
