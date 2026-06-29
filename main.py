import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Form, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config import APP_TITLE, DEMO_MODE
from models import BriefAnalysis, get_db, get_engine, init_db
from citation_extractor import extract_citations
from claim_verifier import verify_citation, _DEMO_BRIEF
from seed_data import load_seed_data


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(get_engine()) as db:
        load_seed_data(db)
    yield


app = FastAPI(title=APP_TITLE, lifespan=lifespan)
templates = Jinja2Templates(directory="templates")


def _base_ctx(request: Request) -> dict:
    return {"request": request, "demo_mode": DEMO_MODE, "app_title": APP_TITLE}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    analyses = db.query(BriefAnalysis).order_by(BriefAnalysis.created_at.desc()).limit(5).all()
    demos = []
    for a in analyses:
        s = a.summary()
        demos.append({"analysis": a, "summary": s})
    ctx = _base_ctx(request)
    ctx.update({"demos": demos, "demo_brief": _DEMO_BRIEF.strip()})
    return templates.TemplateResponse(request, "index.html", ctx)


_MAX_BRIEF_CHARS = 20_000

@app.post("/analyze", response_class=RedirectResponse)
def analyze(
    request: Request,
    brief_text: str = Form(...),
    brief_title: str = Form("Untitled Brief"),
    db: Session = Depends(get_db),
):
    if len(brief_text) > _MAX_BRIEF_CHARS:
        ctx = _base_ctx(request)
        ctx.update({"demos": [], "demo_brief": _DEMO_BRIEF.strip(),
                    "error": f"Brief too long ({len(brief_text):,} chars). Maximum is {_MAX_BRIEF_CHARS:,} characters."})
        return templates.TemplateResponse(request, "index.html", ctx, status_code=422)
    citations = extract_citations(brief_text)

    results = []
    for citation in citations:
        result = verify_citation(citation)
        results.append(result)

    analysis = BriefAnalysis(
        title=brief_title.strip() or "Untitled Brief",
        raw_text=brief_text,
        citations_json=json.dumps([c.to_dict() for c in citations]),
        results_json=json.dumps(results),
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)

    return RedirectResponse(url=f"/result/{analysis.id}", status_code=303)


@app.get("/result/{analysis_id}", response_class=HTMLResponse)
def result(analysis_id: int, request: Request, db: Session = Depends(get_db)):
    analysis = db.get(BriefAnalysis, analysis_id)
    if analysis is None:
        return HTMLResponse("<h1>Not found</h1>", status_code=404)
    results = analysis.get_results()
    summary = analysis.summary()
    ctx = _base_ctx(request)
    ctx.update({"analysis": analysis, "results": results, "summary": summary})
    return templates.TemplateResponse(request, "result.html", ctx)


@app.get("/api/stats")
def api_stats(db: Session = Depends(get_db)):
    total = db.query(BriefAnalysis).count()
    return JSONResponse({"status": "ok", "total_analyses": total, "demo_mode": DEMO_MODE})
