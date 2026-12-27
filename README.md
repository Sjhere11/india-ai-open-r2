# Twiggy Genie

Order food through an MCP server or Genie, the web chat. Both use the same eight tools.

## Setup
    pip install -r requirements.txt
    cp .env.example .env   # then export the values
    uvicorn main:app --reload
    python test_app.py     # needs: pip install fastapi httpx

## Test login
`demo` / `demo1234` (vegetarian, peanut allergy, Hyderabad)

## MCP
Endpoint `/mcp` (Streamable HTTP), bearer token per user. Get a test token:

    curl -X POST https://YOUR-APP/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'

## Feature status
| Feature | Status |
| --- | --- |
| Auth and profile | Done (basic) |
| Search, menus, cart, order lifecycle | Done. Simulator moves one step a minute |
| Eight MCP tools, confirmation id enforced | Done; not yet tried in Claude Desktop, Cursor or Inspector |
| Genie chat, tool trace, cart panel | Done. Replies are not token-streamed |
| Guardrails in code | Done |
| Evals on the 40 intents | **Not done** |
| Provided dataset | **Not loaded.** `data/` holds a few made-up sample rows |

## AI usage log
The code was written with Claude (Anthropic) on 27 Dec 2026, under deadline. Checked by `test_app.py`: auth on `/mcp`, tool count, allergen and diet blocks, invented and stale confirmation ids, cancellation.
