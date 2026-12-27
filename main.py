import json
from fastapi import Body, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
import genie, store, tools

app = FastAPI(title="Twiggy Genie")
try:
    store.signup("demo", "demo1234", {"diet": "veg", "allergens": ["peanut"], "city": "Hyderabad", "budget": 500})
except store.Refused:
    pass


@app.exception_handler(store.Refused)
def refused(_, error):
    return JSONResponse({"error": str(error)}, status_code=400)


def auth(header):
    return store.user_for(header[7:]) if header.lower().startswith("bearer ") else None


def need(header):
    user = auth(header)
    return user or None


UNAUTHORIZED = JSONResponse({"error": "missing or invalid bearer token"}, 401, {"WWW-Authenticate": "Bearer"})


@app.get("/")
def home():
    return FileResponse(store.HERE / "static/index.html")


@app.post("/api/signup")
def signup(body: dict = Body(...)):
    return {"token": store.signup(str(body.get("username", "")), str(body.get("password", "")), body)}


@app.post("/api/login")
def login(body: dict = Body(...)):
    return {"token": store.login(str(body.get("username", "")), str(body.get("password", "")))}


@app.post("/api/eval/token")
def eval_token(body: dict = Body(...)):
    import secrets
    return {"token": store.signup("eval_" + secrets.token_hex(6), secrets.token_hex(12), body)}


@app.get("/api/cart")
def cart(authorization: str = Header("")):
    user = need(authorization)
    return store.view_cart(user) if user else UNAUTHORIZED


@app.post("/api/chat")
def chat(body: dict = Body(...), authorization: str = Header("")):
    user = need(authorization)
    if not user:
        return UNAUTHORIZED
    events = genie.chat(user, str(body.get("message", ""))[:500])
    return StreamingResponse((f"data: {json.dumps(e)}\n\n" for e in events), media_type="text/event-stream")


@app.get("/mcp")
def mcp_get():
    return Response(status_code=405, headers={"Allow": "POST"})


@app.post("/mcp")
async def mcp(request: Request):
    """MCP Streamable HTTP, stateless, plain JSON responses."""
    user = auth(request.headers.get("authorization", ""))
    if not user:
        return UNAUTHORIZED
    try:
        msg = await request.json()
        method, mid = msg.get("method"), msg.get("id")
    except (ValueError, AttributeError):
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}, 400)
    if mid is None:
        return Response(status_code=202)
    params = msg.get("params") or {}
    ok = lambda result: {"jsonrpc": "2.0", "id": mid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "twiggy", "version": "1.0.0"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": n, "description": d, "inputSchema": i, "outputSchema": o}
                             for n, (d, i, o) in tools.SPECS.items()]})
    if method == "tools/call":
        try:
            out = tools.call(user, params.get("name"), params.get("arguments") or {})
            return ok({"content": [{"type": "text", "text": json.dumps(out)}], "structuredContent": out})
        except store.Refused as e:
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}}
