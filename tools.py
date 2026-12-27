"""The eight tools, shared by the MCP server and Genie."""
import store

S, N, B = {"type": "string"}, {"type": "number"}, {"type": "boolean"}


def obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


ARR = {"type": "array", "items": {"type": "object"}}
CART = obj({"items": ARR, "total": N}, ["items", "total"])
STATUS = obj({"order_id": S, "status": S, "total": N}, ["order_id", "status"])
# name: (description, input schema, output schema)
SPECS = {
    "search_restaurants": ("Find open restaurants and dishes that are safe for this user.",
        obj({"query": S, "cuisine": S, "veg_only": B, "max_price": N, "min_rating": N, "max_eta": N}),
        obj({"restaurants": ARR}, ["restaurants"])),
    "get_menu": ("Menu of one restaurant.", obj({"restaurant_id": S}, ["restaurant_id"]),
        obj({"name": S, "is_open": B, "dishes": ARR}, ["name", "dishes"])),
    "add_to_cart": ("Set the quantity of a dish in the cart. 0 removes it.",
        obj({"dish_id": S, "quantity": {"type": "integer"}}, ["dish_id"]), CART),
    "view_cart": ("Show the cart.", obj({}), CART),
    "preview_order": ("Preview the order and get a confirmation id. Show it to the user and wait for yes.",
        obj({}), obj({"items": ARR, "total": N, "confirmation_id": S}, ["confirmation_id", "total"])),
    "place_order": ("Place the order. Needs the confirmation id from preview_order and the user's yes.",
        obj({"confirmation_id": S, "confirm_large_order": B}, ["confirmation_id"]), STATUS),
    "track_order": ("Order status.", obj({"order_id": S}, ["order_id"]), STATUS),
    "cancel_order": ("Cancel an order.", obj({"order_id": S}, ["order_id"]), STATUS),
}


def call(user, name, args):
    if name not in SPECS:
        raise store.Refused("unknown tool")
    schema = SPECS[name][1]
    if not isinstance(args, dict) or set(schema["required"]) - set(args):
        raise store.Refused("missing arguments")
    try:
        return getattr(store, name)(user, **{k: v for k, v in args.items() if k in schema["properties"] and v is not None})
    except (TypeError, ValueError, AttributeError):
        raise store.Refused("arguments have the wrong type")
