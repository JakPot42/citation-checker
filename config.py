import os

ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
DEMO_MODE: bool = os.getenv("DEMO_MODE", "True").lower() in ("true", "1", "yes")
CLAUDE_MODEL: str = "claude-haiku-4-5-20251001"
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./citation_checker.db")
APP_TITLE: str = "Citation Hallucination Checker"

COURTLISTENER_BASE = "https://www.courtlistener.com"
COURTLISTENER_API = f"{COURTLISTENER_BASE}/api/rest/v4"
COURTLISTENER_TIMEOUT = 10  # seconds

# Max opinion text chars sent to Claude for claim verification
OPINION_TEXT_LIMIT = 4000
