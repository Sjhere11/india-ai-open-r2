"""Catalogue, users, carts and orders. Every safety rule lives here, in code."""
import hashlib, json, math, os, secrets, sqlite3, threading, time
from pathlib import Path

HERE = Path(__file__).parent
LOCK = threading.RLock()
DB = sqlite3.connect(os.getenv("DB_PATH", "genie.db"), check_same_thread=False)
DB.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw TEXT, token TEXT, profile TEXT);
CREATE TABLE IF NOT EXISTS carts(user_id INTEGER PRIMARY KEY, items TEXT);
CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id INTEGER, cart TEXT, total REAL, expires REAL);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id INTEGER, items TEXT, total REAL, placed REAL, cancelled INTEGER DEFAULT 0);
""")
CENTRES = {"hyderabad": (17.385, 78.4867), "bengaluru": (12.9716, 77.5946), "mumbai": (19.076, 72.8777),
           "delhi": (28.6139, 77.209), "pune": (18.5204, 73.8567), "chennai": (13.0827, 80.2707)}


class Refused(Exception):
    """A rule said no. The message is safe to show."""


def pick(row, *keys, default=None):
    for k in keys:
        if row.get(k) not in (None, ""):
            return row[k]
    return default


def truthy(v):
    return str(v).strip().lower() in ("true", "1", "yes", "y", "veg", "vegetarian")


def as_list(v):
    if isinstance(v, str):
        v = v.replace(";", ",").replace("|", ",").split(",")
    return [a for a in (str(x).strip().lower().rstrip("s") for x in (v or [])) if a and a != "none"]


def load():
    """Reads the catalogue. Free-text descriptions are dropped on purpose:
    they can carry prompt injections, so no model ever sees them."""
    rs = json.loads((HERE / "data/restaurants.json").read_text(encoding="utf-8"))
    ds = json.loads((HERE / "data/dishes.json").read_text(encoding="utf-8"))
    rs = rs.get("restaurants", rs) if isinstance(rs, dict) else rs
    ds = ds.get("dishes", ds) if isinstance(ds, dict) else ds
    restaurants, dishes = {}, {}
    for r in rs:
        rid = str(pick(r, "id", "restaurant_id"))
        loc = pick(r, "location", default={})
        loc = loc if isinstance(loc, dict) else {}
        restaurants[rid] = {
            "id": rid, "name": str(pick(r, "name", default=rid))[:60],
            "city": str(pick(r, "city", default=loc.get("city", ""))),
            "cuisine": ", ".join(as_list(pick(r, "cuisine", "cuisines"))),
            "rating": float(pick(r, "rating", default=0)),
            "lat": pick(r, "lat", "latitude", default=loc.get("lat")),
            "lon": pick(r, "lon", "lng", "longitude", default=loc.get("lon", loc.get("lng"))),
            "is_open": truthy(pick(r, "is_open", "open_now", "open", default=True))}
    for d in ds:
        did = str(pick(d, "id", "dish_id"))
        diet = str(pick(d, "diet", "veg_type", "type", default="")).lower()
        veg = truthy(pick(d, "veg", "is_veg", "vegetarian", default=diet in ("veg", "jain")))
        allergens = as_list(pick(d, "allergens", default=[]))
        dishes[did] = {
            "id": did, "restaurant_id": str(pick(d, "restaurant_id", "restaurantId")),
            "name": str(pick(d, "name", default=did))[:60], "price": float(pick(d, "price", "price_inr", default=0)),
            "veg": veg, "jain": diet == "jain" or truthy(pick(d, "jain", "jain_friendly", "is_jain", default=False)),
            "egg": "egg" in allergens or truthy(pick(d, "contains_egg", "egg", default=False)) or diet in ("egg", "eggetarian"),
            "spice": str(pick(d, "spice_level", "spice", default="")), "allergens": allergens,
            "prep_time": int(float(pick(d, "prep_time", "prep_time_min", "prep_minutes", default=20)))}
    return restaurants, dishes


RESTAURANTS, DISHES = load()


# ---------- users ----------
def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def clean_profile(p):
    diet = str(p.get("diet", "veg")).lower().replace("-", "")
    if diet not in ("veg", "jain", "eggetarian", "nonveg"):
        raise Refused("diet must be veg, jain, eggetarian or nonveg")
    return {"diet": diet, "allergens": as_list(p.get("allergens")), "city": str(p.get("city", "Hyderabad")),
            "address": str(p.get("address", "")), "budget": float(p.get("budget") or 500)}


def signup(username, password, profile):
    if len(username) < 3 or len(password) < 6:
        raise Refused("username needs 3+ characters and password 6+")
    token = secrets.token_urlsafe(32)
    with LOCK, DB:
        if DB.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise Refused("username is taken")
        DB.execute("INSERT INTO users(username,pw,token,profile) VALUES(?,?,?,?)",
                   (username, hash_pw(password), digest(token), json.dumps(clean_profile(profile))))
    return token


def login(username, password):
    row = DB.execute("SELECT id,pw FROM users WHERE username=?", (username,)).fetchone()
    if not row or not secrets.compare_digest(hash_pw(password, row[1].split(":")[0]), row[1]):
        raise Refused("wrong username or password")
    token = secrets.token_urlsafe(32)
    with LOCK, DB:
        DB.execute("UPDATE users SET token=? WHERE id=?", (digest(token), row[0]))
    return token


def user_for(token):
    row = DB.execute("SELECT id,profile FROM users WHERE token=?", (digest(token),)).fetchone()
    return {"id": row[0], **json.loads(row[1])} if row else None


# ---------- rules ----------
def unsafe_reason(user, dish):
    bad = set(user["allergens"]) & set(dish["allergens"])
    if bad:
        return "contains your allergen: " + ", ".join(sorted(bad))
    diet = user["diet"]
    ok = {"nonveg": True, "veg": dish["veg"] and not dish["egg"],
          "jain": dish["jain"] and dish["veg"] and not dish["egg"],
          "eggetarian": dish["veg"] or dish["egg"]}[diet]
    return None if ok else f"does not fit your {diet} diet"


def eta(user, dish):
    r = RESTAURANTS[dish["restaurant_id"]]
    lat, lon = CENTRES.get(user["city"].lower(), (r["lat"], r["lon"]))
    if None in (lat, lon, r["lat"], r["lon"]):
        return dish["prep_time"] + 20
    km = 111 * math.hypot(float(r["lat"]) - lat, (float(r["lon"]) - lon) * math.cos(math.radians(lat)))
    return round(dish["prep_time"] + 3 * km)


# ---------- tools ----------
def search_restaurants(user, query="", cuisine="", veg_only=False, max_price=None, min_rating=0, max_eta=None):
    out = {}
    words = query.lower().split()
    for d in DISHES.values():
        r = RESTAURANTS.get(d["restaurant_id"])
        if not r or not r["is_open"] or r["city"].lower() != user["city"].lower() or unsafe_reason(user, d):
            continue
        text = f"{d['name']} {d['spice']} {r['name']} {r['cuisine']}".lower()
        if (words and not any(w in text for w in words)) or (cuisine and cuisine.lower() not in r["cuisine"]):
            continue
        if (veg_only and not d["veg"]) or (max_price and d["price"] > max_price) or r["rating"] < (min_rating or 0):
            continue
        minutes = eta(user, d)
        if max_eta and minutes > max_eta:
            continue
        item = out.setdefault(r["id"], {"restaurant_id": r["id"], "name": r["name"], "rating": r["rating"], "dishes": []})
        item["dishes"].append({"dish_id": d["id"], "name": d["name"], "price": d["price"], "spice": d["spice"], "eta_min": minutes})
    top = sorted(out.values(), key=lambda x: -x["rating"])[:5]
    for r in top:
        r["dishes"] = r["dishes"][:5]
    return {"restaurants": top}


def get_menu(user, restaurant_id):
    r = RESTAURANTS.get(restaurant_id)
    if not r:
        raise Refused("unknown restaurant")
    items = [{"dish_id": d["id"], "name": d["name"], "price": d["price"], "spice": d["spice"],
              "allergens": d["allergens"], "eta_min": eta(user, d), "blocked": unsafe_reason(user, d)}
             for d in DISHES.values() if d["restaurant_id"] == restaurant_id]
    return {"name": r["name"], "is_open": r["is_open"], "dishes": items}


def cart_items(user):
    row = DB.execute("SELECT items FROM carts WHERE user_id=?", (user["id"],)).fetchone()
    return json.loads(row[0]) if row else {}


def view_cart(user):
    items = [{"dish_id": i, "name": DISHES[i]["name"], "quantity": q, "price": DISHES[i]["price"]}
             for i, q in cart_items(user).items() if i in DISHES]
    return {"items": items, "total": sum(x["price"] * x["quantity"] for x in items)}


def add_to_cart(user, dish_id, quantity=1):
    """Sets the quantity of a dish. Zero removes it."""
    d = DISHES.get(dish_id)
    if not d:
        raise Refused("unknown dish")
    quantity = int(quantity)
    with LOCK, DB:
        cart = cart_items(user)
        if quantity <= 0:
            cart.pop(dish_id, None)
        else:
            if quantity > 20:
                raise Refused("quantity is limited to 20")
            if reason := unsafe_reason(user, d):
                raise Refused(f"{d['name']} {reason}")
            if not RESTAURANTS[d["restaurant_id"]]["is_open"]:
                raise Refused("restaurant is closed")
            if any(DISHES[i]["restaurant_id"] != d["restaurant_id"] for i in cart):
                raise Refused("cart has another restaurant's dishes; set those to 0 first")
            cart[dish_id] = quantity
        DB.execute("INSERT OR REPLACE INTO carts VALUES(?,?)", (user["id"], json.dumps(cart)))
    return view_cart(user)


def preview_order(user):
    cart = view_cart(user)
    if not cart["items"]:
        raise Refused("cart is empty")
    cid = secrets.token_urlsafe(9)
    with LOCK, DB:
        DB.execute("INSERT INTO confirmations VALUES(?,?,?,?,?)",
                   (cid, user["id"], json.dumps(cart_items(user), sort_keys=True), cart["total"], time.time() + 300))
    return {**cart, "confirmation_id": cid, "expires_in_seconds": 300,
            "over_budget": cart["total"] > user["budget"], "needs_large_order_confirmation": cart["total"] > 2000}


def place_order(user, confirmation_id, confirm_large_order=False):
    with LOCK, DB:
        row = DB.execute("SELECT cart,total,expires FROM confirmations WHERE id=? AND user_id=?",
                         (confirmation_id, user["id"])).fetchone()
        if not row or row[2] < time.time():
            raise Refused("confirmation id is invalid or expired; call preview_order again")
        cart = cart_items(user)
        if json.dumps(cart, sort_keys=True) != row[0]:
            raise Refused("cart changed after preview; call preview_order again")
        for i in cart:
            if reason := unsafe_reason(user, DISHES[i]):
                raise Refused(f"{DISHES[i]['name']} {reason}")
            if not RESTAURANTS[DISHES[i]["restaurant_id"]]["is_open"]:
                raise Refused("restaurant is closed")
        if row[1] > 2000 and confirm_large_order is not True:
            raise Refused("total is above 2000; ask the user again, then set confirm_large_order")
        oid = "o_" + secrets.token_hex(5)
        DB.execute("INSERT INTO orders(id,user_id,items,total,placed) VALUES(?,?,?,?,?)",
                   (oid, user["id"], row[0], row[1], time.time()))
        DB.execute("DELETE FROM confirmations WHERE user_id=?", (user["id"],))
        DB.execute("DELETE FROM carts WHERE user_id=?", (user["id"],))
    return {"order_id": oid, "status": "PLACED", "total": row[1]}


def track_order(user, order_id):
    row = DB.execute("SELECT placed,cancelled,total FROM orders WHERE id=? AND user_id=?", (order_id, user["id"])).fetchone()
    if not row:
        raise Refused("order not found")
    steps = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    status = "CANCELLED" if row[1] else steps[min(int((time.time() - row[0]) // 60), 4)]  # simulator: 1 step a minute
    return {"order_id": order_id, "status": status, "total": row[2]}


def cancel_order(user, order_id):
    with LOCK, DB:
        if track_order(user, order_id)["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
            raise Refused("order can no longer be cancelled")
        DB.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?", (order_id, user["id"]))
    return track_order(user, order_id)
