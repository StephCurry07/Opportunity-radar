import os
from dotenv import load_dotenv

from .collision_service import generate_analysis

load_dotenv()


def analyze_opportunities(data):
    # MVP: collision_service loads feeds.jsonl and calls Gemini once.
    # Keep this wrapper so backend/app.py stays stable.
    return generate_analysis(data)


