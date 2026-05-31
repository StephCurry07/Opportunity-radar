from typing import Any, Dict

from fastapi import FastAPI, Request
from backend.services.analyzer import analyze_opportunities
from backend.services.collision_service import load_feeds
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


sample_data = {
    "github": {
        "stars": ["LangGraph", "OpenTelemetry", "CrewAI"],
        "repos": ["TraceRoot", "JobAutoApply"],
    },
    "gmail": [
        {
            "subject": "Datadog AI Agents Hackathon",
            "body": "Build AI-powered observability solutions using AI agents.",
        },
        {
            "subject": "Good First Issues in LangGraph",
            "body": "Several OSS contribution opportunities are available.",
        },
    ],
}


@app.get("/")
def home():
    return {"message": "Opportunity Radar API", "status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok", "feeds": len(load_feeds())}


@app.get("/feeds")
def feeds():
    items = load_feeds()
    return {"count": len(items), "items": items}


@app.post("/analyze")
async def analyze(request: Request):
    print("[POST /analyze] received")

    payload: Dict[str, Any] = sample_data
    try:
        body = await request.json()
        if isinstance(body, dict) and body:
            payload = {**sample_data, **body}
    except Exception:
        pass

    return analyze_opportunities(payload)


