# Architecture

```mermaid
flowchart LR
  Assistant[MCP client] -->|/mcp + bearer| API[FastAPI]
  Web[Genie web page] -->|/api/chat| API
  API --> Genie[genie.py]
  Genie --> LLM[Groq LLM]
  Genie --> Tools[tools.py]
  API --> Tools
  Tools --> Store[store.py: rules]
  Store --> DB[(SQLite)]
  Store --> Data[catalogue JSON]
```

## Data model
users(username, password hash, token hash, profile), carts(user, items), confirmations(id, user, cart snapshot, total, expiry), orders(id, user, items, total, placed, cancelled).

## Trade-offs
- The confirmation id is checked in code: it belongs to one user, expires in 5 minutes and matches the exact cart.
- Genie's model has no `place_order`; code calls it only after the user's "yes".
- Restaurant descriptions are never loaded into tool results, so injected text there cannot reach the model.
- SQLite and in-memory chat history are simple, but reset when the host restarts.
- One token per user: logging in again replaces it.
