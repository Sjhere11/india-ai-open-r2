import streamlit as st

from agent import reply


def secret(*names):
    for name in names:
        try:
            if st.secrets.get(name):
                return str(st.secrets[name]).strip()
        except FileNotFoundError:
            pass
    return ""


st.title("Store support")
st.caption("Demo store. Ask about shipping, returns, refunds, cancellation or payments.")

chat = st.session_state.setdefault("chat", [])
closed = st.session_state.get("closed")

for role, text in chat:
    st.chat_message(role).write(text)

if note := st.session_state.get("note"):
    st.info(note)

if closed:
    st.warning(f"Handed to a human. Reason: {closed}.")
    if st.button("Start a new chat"):
        st.session_state.clear()
        st.rerun()
elif question := st.chat_input("Type your question"):
    key = secret("GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
    answer, reason, note = reply(question, key, secret("MODEL") or None)
    chat += [("user", question), ("assistant", answer)]
    st.session_state["closed"] = reason
    st.session_state["note"] = note
    st.rerun()
