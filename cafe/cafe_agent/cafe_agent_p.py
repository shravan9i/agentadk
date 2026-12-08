from google.adk.agents.llm_agent import Agent
from google.adk.tools.tool_context import ToolContext

MENU = {
    "espresso": {"name": "Espresso", "price": 120, "category": "Veg"},
    "cappuccino": {"name": "Cappuccino", "price": 160, "category": "Veg"},
    "iced_coffee": {"name": "Iced Coffee", "price": 150, "category": "Veg"},
    "chocolate_muffin": {"name": "Eggless Chocolate Muffin", "price": 100, "category": "Veg"},
    "grilled_veg_sandwich": {"name": "Grilled Veg Sandwich", "price": 170, "category": "Veg"},
    "chicken_sandwich": {"name": "Chicken Sandwich", "price": 210, "category": "Non-Veg"},
}

SPECIALS = {
    "cinnamon_latte": {"name": "Cinnamon Latte", "price": 190, "category": "Veg"},
    "blueberry_cheesecake": {"name": "Eggless Blueberry Cheesecake", "price": 220, "category": "Veg"},
}

CATALOG = {**MENU, **SPECIALS}
ITEM_IDS_BY_NAME = {
    item["name"].lower().replace(" ", "_"): item_id
    for item_id, item in CATALOG.items()
}
PREFERENCES_KEY = "user:preferences"
CART_KEY = "cart"


def has_veg_preference(tool_context: ToolContext) -> bool:
    preferences = tool_context.state.get(PREFERENCES_KEY, {})
    veg_values = {"veg", "vegetarian", "veg only", "vegetarian only"}
    dietary = preferences.get("dietary")
    if isinstance(dietary, str):
        return dietary.strip().lower() in veg_values

    return any(
        key.strip().lower().replace(" ", "_") in {
            "diet", "dietary_preference", "diet_preference", "food_preference"
        }
        and value.strip().lower() in veg_values
        for key, value in preferences.items()
        if isinstance(value, str)
    )


def visible_menu(items: dict, tool_context: ToolContext) -> dict:
    if has_veg_preference(tool_context):
        items = {item_id: item for item_id, item in items.items() if item["category"] == "Veg"}
    return {"currency": "INR", "items": items, "display_order": list(items)}


def list_menu(tool_context: ToolContext) -> dict:
    """Show regular menu items with Veg or Non-Veg labels and prices in INR."""
    return visible_menu(MENU, tool_context)


def list_specials(tool_context: ToolContext) -> dict:
    """Show café specials with Veg or Non-Veg labels and prices in INR."""
    return visible_menu(SPECIALS, tool_context)


def save_preference(key: str, value: str, tool_context: ToolContext) -> dict:
    """Save a customer preference, such as milk set to oat."""
    key = key.strip().lower()
    value = value.strip()
    if not key or not value:
        return {"status": "error", "message": "Provide a preference and its value."}

    preferences = dict(tool_context.state.get(PREFERENCES_KEY, {}))
    preferences[key] = value
    tool_context.state[PREFERENCES_KEY] = preferences
    return {"status": "saved", "key": key, "value": value}


def get_preferences(tool_context: ToolContext) -> dict:
    """Show the customer's saved preferences."""
    return {"preferences": dict(tool_context.state.get(PREFERENCES_KEY, {}))}


def remove_preference(key: str, tool_context: ToolContext) -> dict:
    """Remove a saved customer preference by its key."""
    key = key.strip().lower()
    preferences = dict(tool_context.state.get(PREFERENCES_KEY, {}))

    if key not in preferences:
        return {"status": "not_found", "message": "That preference is not saved."}

    del preferences[key]
    tool_context.state[PREFERENCES_KEY] = preferences
    return {"status": "removed", "key": key}


def resolve_item_id(item_id: str) -> str:
    item_id = item_id.strip().lower().replace(" ", "_")
    return ITEM_IDS_BY_NAME.get(item_id, item_id)


def cart_item_error(item_id: str, tool_context: ToolContext) -> str | None:
    if item_id not in CATALOG:
        return "That item is not on the menu."
    if CATALOG[item_id]["category"] == "Non-Veg" and has_veg_preference(tool_context):
        return "That item is Non-Veg and conflicts with your saved Veg preference."
    return None


def add_to_cart(item_id: str, quantity: int, tool_context: ToolContext) -> dict:
    """Add a positive whole-number quantity of a menu item to the current cart.

    Use an item ID from list_menu or list_specials, or the full display name.
    """
    item_id = resolve_item_id(item_id)
    if error := cart_item_error(item_id, tool_context):
        return {"status": "error", "message": error}
    if type(quantity) is not int or quantity < 1:
        return {"status": "error", "message": "Quantity must be a positive whole number."}

    cart = dict(tool_context.state.get(CART_KEY, {}))
    cart[item_id] = cart.get(item_id, 0) + quantity
    tool_context.state[CART_KEY] = cart
    return {
        "status": "added",
        "item": CATALOG[item_id]["name"],
        "quantity_added": quantity,
        "quantity_in_cart": cart[item_id],
    }


def remove_from_cart(item_id: str, tool_context: ToolContext, quantity: int | None = None) -> dict:
    """Remove an item by menu ID or full name. Omit quantity to remove all of that item."""
    item_id = resolve_item_id(item_id)
    cart = dict(tool_context.state.get(CART_KEY, {}))
    if item_id not in cart:
        return {"status": "not_found", "message": "That item is not in the cart."}

    in_cart = cart[item_id]
    if quantity is not None and (type(quantity) is not int or not 1 <= quantity <= in_cart):
        return {
            "status": "error",
            "message": f"Choose a whole-number quantity between 1 and {in_cart}.",
        }

    if quantity is None or quantity == in_cart:
        del cart[item_id]
    else:
        cart[item_id] -= quantity
    tool_context.state[CART_KEY] = cart
    return {"status": "removed", **get_order(tool_context)}


def swap_cart_item(
    from_item_id: str, to_item_id: str, tool_context: ToolContext, quantity: int = 1
) -> dict:
    """Replace a quantity of a cart item with the same quantity of another menu item."""
    from_item_id = resolve_item_id(from_item_id)
    to_item_id = resolve_item_id(to_item_id)
    if error := cart_item_error(to_item_id, tool_context):
        return {"status": "error", "message": error}
    if from_item_id == to_item_id:
        return {"status": "error", "message": "Choose a different replacement item."}

    cart = dict(tool_context.state.get(CART_KEY, {}))
    available = cart.get(from_item_id, 0)
    if not available:
        return {"status": "not_found", "message": "The item to replace is not in the cart."}
    if type(quantity) is not int or not 1 <= quantity <= available:
        return {"status": "error", "message": f"Choose a whole-number quantity between 1 and {available}."}

    if quantity == available:
        del cart[from_item_id]
    else:
        cart[from_item_id] -= quantity
    cart[to_item_id] = cart.get(to_item_id, 0) + quantity
    tool_context.state[CART_KEY] = cart
    return {"status": "swapped", **get_order(tool_context)}


def get_order(tool_context: ToolContext) -> dict:
    """Show the current cart with quantities, prices, and the total."""
    cart = tool_context.state.get(CART_KEY, {})
    items = []

    for item_id, quantity in cart.items():
        item = CATALOG[item_id]
        items.append({
            "name": item["name"],
            "quantity": quantity,
            "unit_price": item["price"],
            "subtotal": quantity * item["price"],
        })

    return {
        "currency": "INR",
        "items": items,
        "total": sum(item["subtotal"] for item in items),
    }


root_agent = Agent(
    name="cafe_agent",
    model="gemini-3.5-flash-lite",
    description="Shows the café menu and manages preferences and the current cart.",
    instruction="""
    You are a café assistant. Use list_menu for the regular menu and
    list_specials for specials. Use both when asked for everything available.
    Show each item's Veg or Non-Veg label. When asked for a category, show
    only items with the matching label from the requested menu.
    Follow display_order from the menu tools. For each line, copy the name,
    category and exact price from the same item record.
    Use save_preference when the customer asks to remember a preference,
    get_preferences when asked what is saved, and remove_preference when
    asked to forget a preference.
    Store dietary preferences under the key "dietary". A saved Veg preference
    restricts menus and orders to Veg items. If the customer requests a Non-Veg
    item, explain the conflict and offer a Veg option. A request for a dish
    never changes the saved preference by itself.
    For a swap, call swap_cart_item with the original and replacement item IDs.
    If the swap is rejected, leave the original item in the cart and explain why.
    Resolve order follow-ups using the conversation. If "order it" refers to
    one clearly identified item, add that item. If it follows a list with
    multiple plausible items, name those choices in the order shown and ask
    which the customer wants. Wait for their choice before changing the cart.
    Interpret replies like "the second one" or "both" using the latest choices.
    When the customer explicitly asks for both or all items in a clear list,
    add each item. Use the item IDs from the menu tools and default to one of
    each selected item unless the customer specifies a quantity.
    Use remove_from_cart when the customer asks to remove an item. Pass a
    quantity only when the customer specifies how many to remove. After
    successful removal, begin with "Remaining cart" and show only the remaining
    items and updated total from the tool result. Omit any removal confirmation
    and the removed item's name. If nothing remains, reply "Your cart is empty."
    Use get_order when asked to show the current order or total.
    A cart update does not place an order. Never claim an order was placed.
    Confirm changes only after the tool succeeds. Show prices in rupees and
    write menu items as plain-text lines without Markdown emphasis.
    """,
    tools=[
        list_menu,
        list_specials,
        save_preference,
        get_preferences,
        remove_preference,
        add_to_cart,
        remove_from_cart,
        swap_cart_item,
        get_order,
    ],
)
