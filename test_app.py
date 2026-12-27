import os
os.environ["DB_PATH"] = ":memory:"
from fastapi.testclient import TestClient
import main, store

c = TestClient(main.app)
tok = c.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500}).json()["token"]
H = {"Authorization": "Bearer " + tok}
rpc = lambda name, **a: c.post("/mcp", headers=H, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                         "params": {"name": name, "arguments": a}}).json()["result"]
user = store.user_for(tok)

assert c.post("/mcp", json={}).status_code == 401
assert len(c.post("/mcp", headers=H, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()["result"]["tools"]) == 8
assert rpc("place_order", confirmation_id="made-up")["isError"]
safe = [d for d in store.DISHES.values() if not store.unsafe_reason(user, d)
        and store.RESTAURANTS[d["restaurant_id"]]["is_open"]]
for d in store.DISHES.values():
    if store.unsafe_reason(user, d):
        assert rpc("add_to_cart", dish_id=d["id"])["isError"], d["name"]
rpc("add_to_cart", dish_id=safe[0]["id"], quantity=1)
cid = rpc("preview_order")["structuredContent"]["confirmation_id"]
rpc("add_to_cart", dish_id=safe[0]["id"], quantity=2)
assert rpc("place_order", confirmation_id=cid)["isError"], "stale preview must fail"
cid = rpc("preview_order")["structuredContent"]["confirmation_id"]
order = rpc("place_order", confirmation_id=cid)["structuredContent"]
assert rpc("cancel_order", order_id=order["order_id"])["structuredContent"]["status"] == "CANCELLED"
print("all tests passed")
