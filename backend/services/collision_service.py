import os
import json
import re
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()


def _build_prompt(payload: Dict[str, Any], feeds: List[Dict[str, Any]]) -> str:
    # Keep prompt short but strict about output.
    return f"""
You are Opportunity Radar (collision/merge layer).

Inputs:
1) user_signals (includes github interests + email signals)
2) ecosystem_feeds (normalized JSON objects)
3) existing_projects (if any)

Goal:
- Select the most relevant opportunities from ecosystem_feeds given the user_signals.
- Rank opportunities from 0-100.
- Produce a SINGLE project idea that has highest leverage: combines the best opportunity + the user signals + any existing projects.

Rules:
- Return ONLY valid JSON (no markdown, no code fences).
- Do not hallucinate sources/URLs. If you use a feed item, use its title and infer source from its `source` field if present.

user_signals:
{json.dumps(payload, indent=2)}

ecosystem_feeds:
{json.dumps(feeds[:50], indent=2)}

existing_projects:
{json.dumps(payload.get('existing_projects', None), indent=2)}

Return format EXACTLY:
{{
  "top_opportunities": [
    {{
      "title": "...",
            "type": "hackathon|open_source|bounty|collaboration|startup|learning|discussion",
            "score": 0,
            "reasons": ["...", "...", "..."],
            "deadline": "YYYY-MM-DD" | null,
            "source": "github_trending|reddit|devpost|gmail|manual" | null
    }},
    {{
      "title": "...",
      "type": "hackathon|open_source|bounty|collaboration|startup|learning",
      "score": 0,
      "reasons": ["...", "...", "..."],
      "deadline": "YYYY-MM-DD" | null,
      "source": "github|gmail" | null
    }},
    {{
      "title": "...",
      "type": "hackathon|open_source|bounty|collaboration|startup|learning",
      "score": 0,
      "reasons": ["...", "...", "..."],
      "deadline": "YYYY-MM-DD" | null,
      "source": "github|gmail" | null
    }}
  ],
  "top_opportunity": {{
    "title": "...",
      "type": "hackathon|open_source|bounty|collaboration|startup|learning|discussion",
      "score": 0,
      "why": ["...", "...", "..."],
      "deadline": "YYYY-MM-DD" | null,
      "source": "github_trending|reddit|devpost|gmail|manual" | null
  }},
  "project_idea": {{
    "name": "...",
    "description": "...",
    "confidence": 0,
    "why_now": "..."
  }}
}}
""".strip()


def _parse_json_loose(text: str) -> Dict[str, Any]:
    t = text.strip()
    if t.startswith("```"):
        t = t.replace("```json", "").replace("```", "").strip()
    return json.loads(t)


def _coerce_int(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except Exception:
        return default


def _load_feeds_jsonl(path: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def load_feeds() -> List[Dict[str, Any]]:
    feeds_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "feeds", "feeds.jsonl")
    return _load_feeds_jsonl(feeds_path)


def _walk_strings(value: Any) -> List[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        parts: List[str] = []
        for item in value.values():
            parts.extend(_walk_strings(item))
        return parts
    if isinstance(value, list):
        parts = []
        for item in value:
            parts.extend(_walk_strings(item))
        return parts
    return []


def _tokens(value: Any) -> List[str]:
    text = " ".join(_walk_strings(value)).lower()
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "using", "into",
        "are", "is", "in", "to", "of", "a", "an", "ai", "llm",
    }
    return [token for token in re.findall(r"[a-z0-9][a-z0-9\-]{1,}", text) if token not in stopwords]


def _feed_text(feed: Dict[str, Any]) -> str:
    return " ".join(
        [
            str(feed.get("title", "")),
            str(feed.get("category", "")),
            " ".join([str(tag) for tag in feed.get("tags", [])]),
            str(feed.get("source", "")),
        ]
    ).lower()


def _filter_feeds(feeds: List[Dict[str, Any]], payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    # MVP deterministic pre-filter: match tags/categories against user keywords.
    interests = payload.get("github", {}).get("stars", []) + payload.get("github", {}).get("repos", [])
    user_keywords = set([str(x).lower() for x in interests if x])
    user_keywords.update(_tokens(payload))

    selected: List[Dict[str, Any]] = []
    for feed in feeds:
        hay = _feed_text(feed)

        if any(k in hay for k in user_keywords):
            selected.append(feed)

    # If too few, fall back to head subset.
    if len(selected) >= 12:
        return selected[:25]
    return (selected + feeds)[:25]


def _deterministic_analysis(payload: Dict[str, Any], feeds: List[Dict[str, Any]]) -> Dict[str, Any]:
    user_tokens = set(_tokens(payload))
    weighted_terms = {
        "observability", "telemetry", "otel", "opentelemetry", "incident",
        "tracing", "slo", "reliability", "debugging", "agents", "automation",
    }

    ranked: List[Dict[str, Any]] = []
    for feed in feeds:
        hay = _feed_text(feed)
        tags = [str(tag).lower() for tag in feed.get("tags", [])]
        matches = sorted({token for token in user_tokens if token in hay})
        tag_matches = sorted({token for token in user_tokens if token in tags})
        strategic_matches = sorted({term for term in weighted_terms if term in hay})

        score = 48 + min(len(matches) * 7, 28) + min(len(tag_matches) * 5, 15)
        if feed.get("category") in {"hackathon", "startup"}:
            score += 6
        if strategic_matches:
            score += min(len(strategic_matches) * 3, 12)
        score = max(0, min(score, 100))

        reasons = []
        if matches:
            reasons.append(f"Matches your signals around {', '.join(matches[:3])}.")
        if strategic_matches:
            reasons.append(f"Sits in a high-leverage cluster: {', '.join(strategic_matches[:3])}.")
        reasons.append(f"Comes from {feed.get('source', 'feed')} as a {feed.get('category', 'opportunity')} item.")

        ranked.append(
            {
                "title": str(feed.get("title", "Untitled opportunity")),
                "type": str(feed.get("category", "open_source")),
                "score": score,
                "reasons": reasons[:3],
                "deadline": feed.get("deadline"),
                "source": feed.get("source"),
                "url": feed.get("url"),
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    top_ops = ranked[:3]
    winner = top_ops[0] if top_ops else {
        "title": "Build an opportunity scout",
        "type": "learning",
        "score": 60,
        "reasons": ["No feeds were available, so start with the core product loop."],
        "deadline": None,
        "source": "manual",
        "url": None,
    }

    project_name = _project_name_from(winner)
    return {
        "top_opportunities": top_ops,
        "top_opportunity": {
            "title": winner["title"],
            "type": winner["type"],
            "score": winner["score"],
            "why": winner["reasons"],
            "deadline": winner.get("deadline"),
            "source": winner.get("source"),
            "url": winner.get("url"),
        },
        "project_idea": {
            "name": project_name,
            "description": (
                f"Create a focused demo that turns signals like GitHub interests, feed trends, "
                f"and existing project context into ranked recommendations for {winner['title']}."
            ),
            "confidence": max(65, min(95, winner["score"])),
            "why_now": "The current feed cluster shows repeated demand around practical AI-assisted developer workflows.",
        },
        "mode": "deterministic",
    }


def _project_name_from(opportunity: Dict[str, Any]) -> str:
    title = re.sub(r"[^a-zA-Z0-9 ]+", " ", opportunity.get("title", "")).strip()
    words = [word for word in title.split() if word.lower() not in {"open", "build", "using", "with"}]
    if not words:
        return "Opportunity Scout"
    return " ".join(words[:4]) + " Scout"


def generate_analysis(payload: Dict[str, Any]) -> Dict[str, Any]:
    feeds = _filter_feeds(load_feeds(), payload)

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return _deterministic_analysis(payload, feeds)

    import google.generativeai as genai

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.5-flash")

    prompt = _build_prompt(payload=payload, feeds=feeds)

    try:
        response = model.generate_content(prompt)
        text = response.text.strip()
        parsed = _parse_json_loose(text)
        parsed["mode"] = "gemini"
    except Exception:
        return _deterministic_analysis(payload, feeds)

    # Normalize for frontend.
    top_ops = parsed.get("top_opportunities") or []
    if isinstance(top_ops, list) and top_ops:
        for op in top_ops:
            op["score"] = _coerce_int(op.get("score"), 0)
            op["reasons"] = op.get("reasons") or []

        best = parsed.get("top_opportunity")
        if not isinstance(best, dict) or not best.get("title"):
            winner = max(top_ops, key=lambda x: x.get("score", 0))
            parsed["top_opportunity"] = {
                "title": winner.get("title", ""),
                "type": winner.get("type", ""),
                "score": winner.get("score", 0),
                "why": winner.get("reasons", [])[:3],
                "deadline": winner.get("deadline", None),
                "source": winner.get("source", None),
            }

    pi = parsed.get("project_idea")
    if isinstance(pi, dict):
        pi["confidence"] = _coerce_int(pi.get("confidence"), 0)

    return parsed

