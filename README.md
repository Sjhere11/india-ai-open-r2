# Store support agent that knows when to stop

A demo support bot for a made-up store. It answers from `kb.md`, following `SKILL.md`, and otherwise hands the chat to a human and closes it.

## How it decides
1. Fraud, complaints, account-specific or rule-tampering messages: hand off without calling the model.
2. Otherwise the model answers only from the help file, or says it can't: hand off.
3. Model unreachable: quote the help section if exactly one topic matches, and say so on screen. Else hand off.

## Run
    pip install -r requirements.txt
    streamlit run app.py
    python test_agent.py

Secrets: `GROQ_API_KEY` or `GEMINI_API_KEY`; `MODEL` is optional.

## Limits
- The whole help file is sent on every question, so it suits small files only.
- Keyword rules can miss rephrased requests.
- The handoff is shown on screen; no ticket is created.
- `test_agent.py` covers handoffs and the fallback, not model answer quality.
