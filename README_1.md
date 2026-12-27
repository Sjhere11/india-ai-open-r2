# Store support agent that knows when to stop

Answers only from `kb.md`, following the rules in `SKILL.md`. It hands off to a human and closes the chat when the request is sensitive, not covered, or the model call fails. The store and its policies are a made-up demo.

## Run
    pip install -r requirements.txt
    streamlit run app.py

Needs `GROQ_API_KEY` and `MODEL` in Streamlit secrets.

## Limits
- The whole help file is sent on every question, so it suits small files only.
- The handoff is shown on screen; no ticket is created.
