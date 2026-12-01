"""Shared helpers for the evaluation scripts. Run them from the project root."""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MODEL = "gemini-3.5-flash"  # same model as ai/llm_feedback.py
RESULTS = ROOT / "benchmarks" / "results"


def use_gemini_key():
    """GOOGLE_API_KEY would win over GEMINI_API_KEY inside the SDK, so drop it."""
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    os.environ.pop("GOOGLE_API_KEY", None)
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY in .env first.")


def ask(prompt, json_reply=True, tries=4):
    """One Gemini call at temperature 0, retried when the service is busy."""
    from google import genai
    from google.genai import errors

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = {"temperature": 0}
    if json_reply:
        config["response_mime_type"] = "application/json"
    for attempt in range(tries):
        try:
            return client.models.generate_content(
                model=MODEL, contents=prompt, config=config).text or ""
        except errors.APIError:
            if attempt == tries - 1:
                raise
            time.sleep(2 ** (attempt + 1))


def ask_json(prompt):
    """Gemini reply parsed as JSON, or None when it is not valid JSON."""
    text = ask(prompt)
    match = re.search(r"[\[{].*[\]}]", text, re.DOTALL)
    try:
        return json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        return None


def parallel(function, items, workers=4):
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(function, items))


def save(name, data):
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / name
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"saved {path.relative_to(ROOT)}")


def pct(part, whole):
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "0/0"
