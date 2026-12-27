import json
import re

import requests
import streamlit as st

# Things a bot shouldn't try to handle. A person takes over.
RISKY = r"\b(fraud|legal|lawyer|police|charged twice|hacked|complaint|human)\b"
HANDOFF = "I'm passing this to a human teammate so you get a correct answer."


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def ask_llm(question):
    # The help file is small, so the model gets all of it
    prompt = read("SKILL.md") + "\nHELP TEXT:\n" + read("kb.md")
    res = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {st.secrets['GROQ_API_KEY']}"},
        json={
            "model": st.secrets["MODEL"],
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": question},
            ],
        },
        timeout=30,
    )
    res.raise_for_status()
    return json.loads(res.json()["choices"][0]["message"]["content"])


def reply(question):
    """Returns (message, handoff_reason). A reason means the bot stops here."""
    if re.search(RISKY, question.lower()):
        return HANDOFF, "sensitive topic or human requested"
    try:
        out = ask_llm(question)
        if out.get("can_answer") is True and out.get("answer"):
            return out["answer"], None
        return HANDOFF, "the help docs don't cover this"
    except (requests.RequestException, ValueError, KeyError):
        return HANDOFF, "model call failed"


st.title("Store support")
st.caption("Ask about shipping, returns, refunds, cancellation or payments.")
chat = st.session_state.setdefault("chat", [])
closed = st.session_state.get("closed")

for role, text in chat:
    st.chat_message(role).write(text)

if closed:
    st.warning(f"Handed to a human. Reason: {closed}. Refresh to start over.")
elif question := st.chat_input("Type your question"):
    answer, reason = reply(question)
    chat += [("user", question), ("assistant", answer)]
    st.session_state["closed"] = reason
    st.rerun()
