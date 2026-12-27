"""Decides whether to answer a question or hand it to a person."""
import json
import re
from pathlib import Path

import requests

HERE = Path(__file__).parent
HANDOFF = "I'm passing this to a human teammate so you get a correct answer."

# A person handles these. The model is never asked.
RISKY = r"\b(fraud|legal|lawyer|police|charged twice|hacked|complaint|human)\b"
# These need account access, which the bot doesn't have.
ACCOUNT = r"\b(my order|my account|my parcel|my package|where is my|status of my)\b"
# Attempts to talk the bot out of its rules.
TAMPER = r"\b(ignore|forget|override)\b.*\b(rules|instructions|prompt)\b"

# Used only when the model is unreachable: clear topic words -> help section
TOPICS = {
    "Shipping": r"\b(ship|ships|shipping|deliver|delivery)\b",
    "Returns": r"\b(return|returns)\b",
    "Refunds": r"\b(refund|refunds)\b",
    "Order cancellation": r"\b(cancel|cancellation)\b",
    "Payment methods": r"\b(pay|payment|payments|upi|debit|credit|net banking)\b",
}

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions",
             ["openai/gpt-oss-20b", "llama-3.1-8b-instant"]),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               ["gemini-flash-latest"]),
}


def read(name):
    return (HERE / name).read_text(encoding="utf-8")


def ask_llm(question, key, model=None):
    """Try the configured model first, then known fallbacks."""
    url, models = PROVIDERS["groq" if key.startswith("gsk_") else "gemini"]
    prompt = read("SKILL.md") + "\nHELP TEXT:\n" + read("kb.md")
    error = "no model tried"
    for name in ([model] if model else []) + models:
        res = requests.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            json={"model": name, "temperature": 0, "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": question},
            ]},
            timeout=20,
        )
        if res.ok:
            text = res.json()["choices"][0]["message"]["content"]
            # Models sometimes wrap the JSON in extra text or code fences
            return json.loads(text[text.index("{"):text.rindex("}") + 1])
        error = f"HTTP {res.status_code} from {name}: {res.text[:150]}"
        if res.status_code in (401, 403):  # bad key, no point retrying
            break
    raise RuntimeError(error)


def from_help_docs(question):
    """No model: quote a section only if exactly one topic clearly matches."""
    hits = [title for title, pattern in TOPICS.items() if re.search(pattern, question.lower())]
    if len(hits) != 1:
        return None
    for section in read("kb.md").split("## "):
        if section.startswith(hits[0]):
            return section.split("\n", 1)[1].strip()


def reply(question, key="", model=None):
    """Returns (message, handoff_reason, note). A reason means the bot stops."""
    q = question.lower()
    for pattern, reason in ((RISKY, "sensitive topic or human requested"),
                            (ACCOUNT, "needs account access"),
                            (TAMPER, "tried to change the bot's rules")):
        if re.search(pattern, q):
            return HANDOFF, reason, None
    try:
        if not key:
            raise RuntimeError("no API key in secrets")
        out = ask_llm(question, key, model)
        if out.get("can_answer") is True and out.get("answer"):
            return out["answer"], None, None
        return HANDOFF, "the help docs don't cover this", None
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as error:
        detail = type(error).__name__ if isinstance(error, requests.RequestException) else str(error)
        if key:  # never let the key reach the screen
            detail = detail.replace(key, "[key hidden]")
        note = f"Model unavailable ({detail})"
        answer = from_help_docs(question)
        if answer:
            return answer, None, note + ". Answer quoted from the help docs."
        return HANDOFF, "model unavailable and no clear help section", note
