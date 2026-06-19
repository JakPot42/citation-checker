import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from config import DATABASE_URL


class Base(DeclarativeBase):
    pass


class BriefAnalysis(Base):
    __tablename__ = "brief_analyses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False, default="Untitled Brief")
    raw_text = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=False, default="[]")
    results_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)

    def get_citations(self) -> list[dict]:
        return json.loads(self.citations_json)

    def get_results(self) -> list[dict]:
        return json.loads(self.results_json)

    def summary(self) -> dict:
        results = self.get_results()
        counts = {"VERIFIED": 0, "NOT_FOUND": 0, "CLAIM_UNSUPPORTED": 0, "UNVERIFIABLE": 0}
        for r in results:
            status = r.get("status", "UNVERIFIABLE")
            counts[status] = counts.get(status, 0) + 1
        counts["total"] = len(results)
        counts["issues"] = counts["NOT_FOUND"] + counts["CLAIM_UNSUPPORTED"]
        return counts


_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
    return _engine


def init_db():
    Base.metadata.create_all(get_engine())


def get_db():
    with Session(get_engine()) as session:
        yield session
