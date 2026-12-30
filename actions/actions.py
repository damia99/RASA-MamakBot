
import json
import re
from pathlib import Path
from difflib import SequenceMatcher
from typing import Any, Dict, List, Text

from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.events import SlotSet, FollowupAction
from rasa_sdk.forms import FormValidationAction
from rasa_sdk.types import DomainDict


# ==========================================
# DATABASE AND HELPER FUNCTIONS
# ==========================================

MENU_PATH = (
    Path(__file__).resolve().parent.parent
    / "database"
    / "menu.json"
)


def load_menu():
    with open(MENU_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "satu": 1,
    "dua": 2,
    "tiga": 3,
    "empat": 4,
    "lima": 5
}


ORDER_INTENTS = {
    "order_food",
    "order_drink",
    "order_food_and_drink",
    "add_item"
}


INTERRUPTION_INTENTS = {
    "cancel_order",
    "check_price",
    "check_order",
    "check_delivery",
    "view_menu",
    "remove_item",
    "out_of_scope",
    "goodbye",
    "finish_order"
}


def normalize(value):
    return str(value or "").strip().lower()


def latest_intent(tracker):
    return tracker.latest_message.get(
        "intent", {}
    ).get("name")


def latest_text(tracker):
    return tracker.latest_message.get("text", "")


def get_entity(tracker, entity_name):
    return next(
        tracker.get_latest_entity_values(entity_name),
        None
    )


def get_cart(tracker):
    return [
        dict(item)
        for item in (tracker.get_slot("cart") or [])
    ]


def get_pending_items(tracker):
    return [
        dict(item)
        for item in (
            tracker.get_slot("pending_items") or []
        )
    ]


def parse_quantity(value):

    text = normalize(value).strip(".!? ")
    text = re.sub(r"^(?:(?:i want|i would like|give me|nak|just)\s+)+", "", text)

    # Strip only known wrappers, never arbitrary text or additional numbers.
    text = re.sub(
        r"(?:\s+(?:please|only|je|sahaja|aja|lah|portions?|cups?|pieces?|pcs))+$",
        "",
        text
    ).strip()

    if text in NUMBER_WORDS:
        return NUMBER_WORDS[text]

    try:
        number = float(text)

        if number.is_integer() and 1 <= number <= 100:
            return int(number)

    except (ValueError, OverflowError):
        pass

    return None


# ==========================================
# SAFE FUZZY MATCHING
# ==========================================

def correct_typo(value, valid_values):

    value = normalize(value)

    if not value:
        return None

    valid_values = list(valid_values)

    # Always prioritize exact matches.
    if value in valid_values:
        return value

    scores = sorted(
        [
            (
                SequenceMatcher(
                    None, value, candidate
                ).ratio(),
                candidate
            )
            for candidate in valid_values
        ],
        reverse=True
    )

    if not scores:
        return None

    best_score, best_match = scores[0]

    second_score = (
        scores[1][0] if len(scores) > 1 else 0
    )

    # Reject weak or ambiguous matches.
    if best_score < 0.88:
        return None

    if best_score - second_score < 0.08:
        return None

    return best_match


def resolve_item(value, category=None):

    menu = load_menu()

    value = normalize(value)

    aliases = menu.get("aliases", {})

    value = aliases.get(value, value)

    all_items = {
        **menu["food"],
        **menu["drinks"]
    }

    if category in ["food", "drinks"]:
        valid_items = menu[category]
    else:
        valid_items = all_items

    if value in valid_items:
        return value

    return correct_typo(
        value,
        valid_items.keys()
    )


def get_category(item):

    menu = load_menu()

    if item in menu["food"]:
        return "food"

    if item in menu["drinks"]:
        return "drinks"

    return None


def get_item_price(item):

    menu = load_menu()

    category = get_category(item)

    if category:
        return menu[category][item]

    return None


# ==========================================
# CUSTOMIZATION HELPERS
# ==========================================

MILD_ALIASES = ("less spicy", "a little spicy", "kurang pedas", "pedas sikit")
NORMAL_ALIASES = ("biasa", "macam biasa", "seperti biasa")
SPICE_ALIASES = {
    "extra pedas": "extra spicy",
    "pedas lebih sikit": "extra spicy",
    "lebih pedas sikit": "extra spicy",
    "lebih pedas": "extra spicy",
    "pedas lebih": "extra spicy",
    "tak nak pedas langsung": "no spicy",
    "tak mahu pedas langsung": "no spicy",
    "tak nak pedas": "no spicy",
    "tak mahu pedas": "no spicy",
    "jangan pedas": "no spicy",
    "tak pedas langsung": "no spicy",
    "tanpa pedas": "no spicy",
}


def resolve_customization(value, category):

    menu = load_menu()

    value = normalize(value)

    value = re.sub(r"^(?:make it|make my food|make my drink|buat|buatkan|nak|saya nak)\s+", "", value)
    value = re.sub(r"(?:\s+(?:please|lah|ya|je|saja|sahaja|boss))+$", "", value.strip(".!? "))
    if category == "food":
        value = re.sub(r"^(?:sambal(?:nya)?|kuah(?:nya)?)\s+", "", value)

    aliases = {
        **{alias: "mild" for alias in MILD_ALIASES},
        **{alias: "normal" for alias in NORMAL_ALIASES},
        **SPICE_ALIASES,
        "not spicy": "no spicy",
        "tak pedas": "no spicy",
        "non spicy": "no spicy",
        "very spicy": "extra spicy",
        "pedas sangat": "extra spicy",
        "extra spcy": "extra spicy",
        "kurang manis": "less sugar",
        "kurang mnis": "less sugar",
        "less sweet": "less sugar",
        "les suger": "less sugar",
        "tanpa gula": "no sugar",
        "sugar free": "no sugar",
        "regular": "normal",
        "default": "normal",
        "no": "normal",
        "no thanks": "normal",
        "no customization": "normal"
    }

    value = aliases.get(value, value)

    if category == "food":

        valid_values = menu[
            "customization"
        ]["spice_levels"]

    else:

        valid_values = menu[
            "customization"
        ]["sugar_levels"]

    return correct_typo(
        value,
        valid_values
    )


# ==========================================
# EXTRACT ITEMS FROM CUSTOMER MESSAGE
# ==========================================

def find_customization(text, category):
    """Recognize preferences in an item phrase when NLU misses the entity."""
    phrases = list(load_menu()["customization"][
        "spice_levels" if category == "food" else "sugar_levels"
    ])
    phrases += list(NORMAL_ALIASES)
    phrases += (list(MILD_ALIASES) + list(SPICE_ALIASES) + ["not spicy", "tak pedas", "very spicy"]
                if category == "food" else
                ["kurang manis", "less sweet", "tanpa gula", "sugar free"])
    pattern = r"(?<!\w)(?:" + "|".join(
        re.escape(phrase) for phrase in sorted(phrases, key=len, reverse=True)
    ) + r")(?!\w)"
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return resolve_customization(match.group(), category) if match else None


def targets_cart_customization(tracker):
    """Keep named/explicit cart edits out of the current item's form slots."""
    return bool(extract_order_items(tracker)) or bool(re.search(
        r"\b(change|update|edit|ubah|tukar|cart)\b", latest_text(tracker), re.IGNORECASE
    ))


def extract_order_items(tracker):
    menu = load_menu()
    message = latest_text(tracker)
    entities = tracker.latest_message.get("entities", [])
    mentions = []

    # Retain offsets so every quantity belongs to at most one item mention.
    for entity in entities:
        kind = entity.get("entity")
        if kind not in {"food_item", "drink_item"}:
            continue
        category = "food" if kind == "food_item" else "drinks"
        item = resolve_item(entity.get("value"), category)
        if item and "start" in entity and "end" in entity:
            span = (entity["start"], entity["end"], item)
            if not any(span[0] < end and span[1] > start
                       for start, end, _ in mentions):
                mentions.append(span)

    # Recover missed menu names as well as messages with no item entities.
    candidates = {item: item for item in {**menu["food"], **menu["drinks"]}}
    candidates.update(menu.get("aliases", {}))
    for alias in sorted(candidates, key=len, reverse=True):
        for match in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)",
                                 message, flags=re.IGNORECASE):
            start, end = match.span()
            if not any(start < old_end and end > old_start
                       for old_start, old_end, _ in mentions):
                mentions.append((start, end, candidates[alias]))
    mentions.sort()

    results = [{"item": item, "category": get_category(item),
                "quantity": None, "customization": None}
               for _, _, item in mentions]
    assigned = [[] for _ in mentions]
    number_pattern = r"(?<![\w.])(?:[+-]?\d+(?:\.\d+)?|" + "|".join(NUMBER_WORDS) + r")(?![\w.])"
    # Only adjacency (optionally with a unit) establishes ownership. A number
    # between two adjacent items is ambiguous; the form must ask instead.
    gap_pattern = r"\s*(?:(?:portions?|cups?|pieces?|pcs)\s*)?"
    for match in re.finditer(number_pattern, message, flags=re.IGNORECASE):
        owners = []
        for index, (start, end, _) in enumerate(mentions):
            if match.end() <= start:
                gap = message[match.end():start]
            elif end <= match.start():
                gap = message[end:match.start()]
            else:
                continue
            if re.fullmatch(gap_pattern, gap, flags=re.IGNORECASE):
                owners.append(index)
        if len(owners) == 1:
            assigned[owners[0]].append(parse_quantity(match.group()))

    for index, (_, end, _) in enumerate(mentions):
        if len(assigned[index]) == 1:
            results[index]["quantity"] = assigned[index][0]
        next_start = mentions[index + 1][0] if index + 1 < len(mentions) else len(message)
        category = results[index]["category"]
        kind = "spice_level" if category == "food" else "sugar_level"
        for entity in entities:
            if entity.get("entity") == kind and end <= entity.get("start", -1) < next_start:
                results[index]["customization"] = resolve_customization(entity.get("value"), category)
                break
        if results[index]["customization"] is None:
            results[index]["customization"] = find_customization(message[end:next_start], category)
    return results


# ==========================================
# SLOT MANAGEMENT
# ==========================================

def current_item_events(item=None):

    item = item or {}

    return [
        SlotSet(
            "current_item",
            item.get("item")
        ),
        SlotSet(
            "current_category",
            item.get("category")
        ),
        SlotSet(
            "current_quantity",
            item.get("quantity")
        ),
        SlotSet(
            "current_customization",
            item.get("customization")
        )
    ]


def reset_order():

    return current_item_events() + [
        SlotSet("cart", []),
        SlotSet("pending_items", []),
        SlotSet("order_type", None),
        SlotSet("location", None),
        SlotSet("total_price", None),
        SlotSet("awaiting_confirmation", False),
        SlotSet("resume_checkout", False),
        SlotSet("awaiting_more_items", False)
    ]


# ==========================================
# ACTION 1: DISPLAY MENU
# ==========================================

class ActionShowMenu(Action):

    def name(self) -> Text:
        return "action_show_menu"

    def run(self, dispatcher, tracker, domain):

        menu = load_menu()

        message = "WELCOME TO MAMAKBOT\n"

        message += "\nFOOD MENU\n"

        for item, price in menu["food"].items():

            message += (
                f"- {item.title()}: RM{price:.2f}\n"
            )

        message += "\nBEVERAGE MENU\n"

        for item, price in menu["drinks"].items():

            message += (
                f"- {item.title()}: RM{price:.2f}\n"
            )

        message += (
            f"\nDelivery fee: "
            f"RM{menu['delivery']['fee']:.2f}"
            "\nSelf-pickup: Free"
            "\n\nWhat would you like to order?"
        )

        dispatcher.utter_message(text=message)

        return []


# ==========================================
# ACTION 2: CHECK PRICE
# ==========================================

class ActionCheckPrice(Action):

    def name(self) -> Text:
        return "action_check_price"

    def run(self, dispatcher, tracker, domain):

        items = extract_order_items(tracker)

        if not items:

            dispatcher.utter_message(
                text=(
                    "Which menu item would you "
                    "like to check?"
                )
            )

            return []

        for item in items:

            name = item["item"]
            price = get_item_price(name)

            dispatcher.utter_message(
                text=(
                    f"{name.title()} costs "
                    f"RM{price:.2f} per item."
                )
            )

        return []


# ==========================================
# ACTION 3: PREPARE ITEM ORDER
# ==========================================

class ActionPrepareItem(Action):

    def name(self) -> Text:
        return "action_prepare_item"

    def run(self, dispatcher, tracker, domain):

        items = extract_order_items(tracker)

        events = [
            SlotSet("awaiting_more_items", False),
            SlotSet("awaiting_confirmation", False),
            SlotSet("total_price", None),
        ]
        if not tracker.get_slot("resume_checkout"):
            events.extend([SlotSet("order_type", None), SlotSet("location", None)])

        if not items:

            events.extend(current_item_events())

            return events

        current = items[0]

        pending = (
            get_pending_items(tracker)
            + items[1:]
        )

        events.extend(
            current_item_events(current)
        )

        events.append(
            SlotSet("pending_items", pending)
        )

        return events


# ==========================================
# ACTION 4: QUEUE ADDITIONAL ITEMS
# ==========================================

class ActionQueueItems(Action):

    def name(self) -> Text:
        return "action_queue_items"

    def run(self, dispatcher, tracker, domain):

        items = extract_order_items(tracker)

        # An order reply to "which item?" fills the empty current item; it
        # must not also enqueue that same item or lose its supplied details.
        if not tracker.get_slot("current_item"):
            return ActionPrepareItem().run(dispatcher, tracker, domain)

        if not items:

            dispatcher.utter_message(
                text=(
                    "I couldn't identify the additional "
                    "item. Please choose from our menu."
                )
            )

            return []

        pending = get_pending_items(tracker)

        pending.extend(items)

        names = ", ".join(
            item["item"].title()
            for item in items
        )

        dispatcher.utter_message(
            text=(
                f"I've queued {names} as your next "
                "order item(s). Let's finish your "
                "current item first."
            )
        )

        return [
            SlotSet("pending_items", pending)
        ]


# ==========================================
# ACTION 5: ADD ITEM TO SHOPPING CART
# ==========================================

class ActionAddToCart(Action):

    def name(self) -> Text:
        return "action_add_to_cart"

    def run(self, dispatcher, tracker, domain):

        item = tracker.get_slot("current_item")

        quantity = parse_quantity(
            tracker.get_slot("current_quantity")
        )

        category = get_category(item)

        customization = (
            tracker.get_slot("current_customization")
            or "normal"
        )

        price = get_item_price(item)

        if (
            not item
            or quantity is None
            or price is None
        ):

            dispatcher.utter_message(
                text="The item information is incomplete."
            )

            return [
                FollowupAction("item_order_form")
            ]

        cart = get_cart(tracker)

        # Merge identical items with identical customization.
        merged = False

        for existing in cart:

            if (
                existing["item"] == item
                and existing["customization"]
                == customization
            ):

                existing["quantity"] += quantity

                merged = True
                break

        if not merged:

            cart.append({
                "item": item,
                "category": category,
                "quantity": quantity,
                "unit_price": price,
                "customization": customization
            })

        dispatcher.utter_message(
            text=(
                f"Added {quantity} x {item.title()} "
                f"({customization}) to your cart."
            )
        )

        return (
            [
                SlotSet("cart", cart),
                SlotSet("total_price", None)
            ]
            + current_item_events()
        )


# ==========================================
# ACTION 6: PROCESS PENDING ITEMS
# ==========================================

class ActionProcessPendingItems(Action):

    def name(self) -> Text:
        return "action_process_pending_items"

    def run(self, dispatcher, tracker, domain):

        pending = get_pending_items(tracker)

        if pending:

            next_item = pending.pop(0)

            dispatcher.utter_message(
                text=(
                    f"Now let's complete your order for "
                    f"{next_item['item'].title()}."
                )
            )

            return (
                current_item_events(next_item)
                + [
                    SlotSet("pending_items", pending),
                    SlotSet("awaiting_more_items", False),
                    FollowupAction("item_order_form")
                ]
            )

        if tracker.get_slot("resume_checkout"):
            return [
                SlotSet("resume_checkout", False),
                SlotSet("awaiting_more_items", False),
                SlotSet("awaiting_confirmation", False),
                FollowupAction("checkout_form"),
            ]

        dispatcher.utter_message(
            response="utter_ask_more_items"
        )

        return [
            SlotSet("awaiting_more_items", True),
            SlotSet("awaiting_confirmation", False),
            FollowupAction("action_listen")
        ]


# ==========================================
# ACTION 7: REMOVE ITEM FROM CART
# ==========================================

class ActionRemoveItem(Action):

    def name(self) -> Text:
        return "action_remove_item"

    def run(self, dispatcher, tracker, domain):

        cart = get_cart(tracker)

        pending = get_pending_items(tracker)

        items = extract_order_items(tracker)

        if not cart and not pending:

            dispatcher.utter_message(
                response="utter_empty_cart"
            )

            return []

        if not items:

            dispatcher.utter_message(
                text=(
                    "Please specify which item "
                    "you would like to remove."
                )
            )

            return []

        removed = []
        missing = []

        for item in items:

            name = item["item"]

            old_count = len(cart) + len(pending)

            cart = [
                entry for entry in cart
                if entry["item"] != name
            ]

            pending = [
                entry for entry in pending
                if entry["item"] != name
            ]

            new_count = len(cart) + len(pending)

            if new_count < old_count:
                removed.append(name.title())
            else:
                missing.append(name.title())

        if removed:

            dispatcher.utter_message(
                text=(
                    "Removed: "
                    + ", ".join(removed)
                    + "."
                )
            )

        if missing:

            dispatcher.utter_message(
                text=(
                    "Not found in your cart: "
                    + ", ".join(missing)
                    + "."
                )
            )

        events = [
            SlotSet("cart", cart),
            SlotSet("pending_items", pending),
            SlotSet("total_price", None),
            SlotSet("awaiting_confirmation", False)
        ]

        if not tracker.active_loop.get("name"):

            events.append(
                SlotSet(
                    "awaiting_more_items",
                    bool(cart)
                )
            )

        return events


# ==========================================
# ACTION 8: DISPLAY SHOPPING CART
# ==========================================

class ActionShowCart(Action):

    def name(self) -> Text:
        return "action_show_cart"

    def run(self, dispatcher, tracker, domain):

        cart = get_cart(tracker)

        pending = get_pending_items(tracker)

        if not cart and not pending:

            dispatcher.utter_message(
                response="utter_empty_cart"
            )

            return []

        message = "YOUR SHOPPING CART\n"

        subtotal = 0.0

        for index, item in enumerate(cart, start=1):

            amount = (
                item["quantity"]
                * item["unit_price"]
            )

            subtotal += amount

            message += (
                f"\n{index}. "
                f"{item['quantity']} x "
                f"{item['item'].title()}"
                f"\nCustomization: "
                f"{item['customization']}"
                f"\nAmount: RM{amount:.2f}\n"
            )

        if pending:

            message += "\nPending items:\n"

            for item in pending:

                message += (
                    f"- {item['item'].title()}\n"
                )

        message += f"\nSubtotal: RM{subtotal:.2f}"

        dispatcher.utter_message(text=message)

        return []


# ==========================================
# ACTION 9: UPDATE CUSTOMIZATION
# ==========================================

class ActionUpdateCustomization(Action):

    def name(self) -> Text:
        return "action_update_customization"

    def run(self, dispatcher, tracker, domain):

        active = tracker.active_loop.get("name") == "item_order_form"
        # An unnamed preference answers the current item, even if quantity
        # is still missing. Named edits below affect completed cart entries.
        if active and not targets_cart_customization(tracker):
            category = get_category(tracker.get_slot("current_item"))
            if category:
                kind = "spice_level" if category == "food" else "sugar_level"
                preference = (resolve_customization(latest_text(tracker), category)
                              or resolve_customization(get_entity(tracker, kind), category))
                if preference:
                    return [SlotSet("current_customization", preference)]
            dispatcher.utter_message(response="utter_invalid_customization")
            return []

        cart = get_cart(tracker)

        if not cart:

            dispatcher.utter_message(
                response="utter_empty_cart"
            )

            return []

        spice = get_entity(
            tracker, "spice_level"
        )

        sugar = get_entity(
            tracker, "sugar_level"
        )

        spice = find_customization(latest_text(tracker), "food") or spice
        sugar = find_customization(latest_text(tracker), "drinks") or sugar

        selected_items = extract_order_items(tracker)

        target_names = {
            item["item"]
            for item in selected_items
        }

        candidates = []

        for index, item in enumerate(cart):

            if target_names and item["item"] not in target_names:
                continue

            if item["category"] == "food" and spice:
                candidates.append((index, spice))

            elif item["category"] == "drinks" and sugar:
                candidates.append((index, sugar))

        if len(candidates) != 1 or len(target_names) > 1:

            dispatcher.utter_message(
                text=(
                    "Please specify the item and its "
                    "customization, for example: "
                    "make nasi lemak extra spicy."
                )
            )

            return []

        index, preference = candidates[0]

        item = cart[index]

        customization = resolve_customization(
            preference,
            item["category"]
        )

        if not customization:

            dispatcher.utter_message(
                response="utter_invalid_customization"
            )

            return []

        item["customization"] = customization

        dispatcher.utter_message(
            text=(
                f"Updated {item['item'].title()} "
                f"to {customization}."
            )
        )

        events = [
            SlotSet("cart", cart),
            SlotSet("total_price", None),
            SlotSet("awaiting_confirmation", False),
        ]
        if not active:
            events.append(SlotSet("awaiting_more_items", True))
        return events


# ==========================================
# ACTION 10: PREPARE CHECKOUT
# ==========================================

def unfinished_order_action(tracker):
    """Do not omit an in-progress item or queued items from checkout."""
    if (tracker.active_loop.get("name") == "item_order_form"
            or any(tracker.get_slot(slot) is not None for slot in
                   ("current_item", "current_quantity", "current_customization"))):
        return "item_order_form"
    if get_pending_items(tracker):
        return "action_process_pending_items"
    return None


def guard_checkout(dispatcher, tracker):
    next_action = unfinished_order_action(tracker)
    if next_action:
        dispatcher.utter_message(response="utter_finish_current_item")
        return [FollowupAction(next_action)]
    return []


class ActionPauseCheckout(Action):
    def name(self) -> Text:
        return "action_pause_checkout"

    def run(self, dispatcher, tracker, domain):
        return [SlotSet("resume_checkout", True), SlotSet("total_price", None),
                SlotSet("awaiting_confirmation", False)]


class ActionPrepareCheckout(Action):

    def name(self) -> Text:
        return "action_prepare_checkout"

    def run(self, dispatcher, tracker, domain):

        blocked = guard_checkout(dispatcher, tracker)
        if blocked:
            return blocked

        cart = get_cart(tracker)

        if not cart:

            dispatcher.utter_message(
                response="utter_empty_cart"
            )

            return [
                SlotSet("awaiting_more_items", False),
                SlotSet("awaiting_confirmation", False),
                FollowupAction("action_listen")
            ]

        return [
            SlotSet("order_type", None),
            SlotSet("location", None),
            SlotSet("total_price", None),
            SlotSet("awaiting_more_items", False),
            SlotSet("awaiting_confirmation", False)
        ]


# ==========================================
# ACTION 11: CALCULATE TOTAL
# ==========================================

class ActionCalculateTotal(Action):

    def name(self) -> Text:
        return "action_calculate_total"

    def run(self, dispatcher, tracker, domain):

        blocked = guard_checkout(dispatcher, tracker)
        if blocked:
            return blocked

        menu = load_menu()

        cart = get_cart(tracker)

        order_type = tracker.get_slot("order_type")

        location = tracker.get_slot("location")

        if not cart:

            dispatcher.utter_message(
                response="utter_empty_cart"
            )

            return [
                SlotSet("awaiting_confirmation", False),
                FollowupAction("action_listen")
            ]

        if order_type not in ["delivery", "pickup"]:

            dispatcher.utter_message(
                response="utter_invalid_order_type"
            )

            return [
                FollowupAction("checkout_form")
            ]

        if order_type == "delivery" and not location:

            return [
                FollowupAction("checkout_form")
            ]

        subtotal = 0.0

        message = "YOUR ORDER SUMMARY\n"

        for index, item in enumerate(cart, start=1):

            amount = (
                item["quantity"]
                * item["unit_price"]
            )

            subtotal += amount

            message += (
                f"\n{index}. "
                f"{item['quantity']} x "
                f"{item['item'].title()}"
                f"\nCustomization: "
                f"{item['customization']}"
                f"\nAmount: RM{amount:.2f}\n"
            )

        fee = menu[order_type]["fee"]

        total = round(subtotal + fee, 2)

        estimated_time = menu[
            order_type
        ]["estimated_time"]

        message += (
            f"\nSubtotal: RM{subtotal:.2f}"
        )

        if order_type == "delivery":

            message += (
                f"\nDelivery address: {location}"
                f"\nDelivery fee: RM{fee:.2f}"
            )

        else:

            message += (
                "\nOrder type: Self-pickup"
                "\nPickup fee: RM0.00"
            )

        message += (
            f"\n\nTOTAL: RM{total:.2f}"
            f"\nEstimated time: {estimated_time}"
        )

        dispatcher.utter_message(text=message)

        return [
            SlotSet("total_price", total),
            SlotSet("awaiting_confirmation", True)
        ]


# ==========================================
# ACTION 12: ESTIMATE DELIVERY
# ==========================================

class ActionEstimateDelivery(Action):

    def name(self) -> Text:
        return "action_estimate_delivery"

    def run(self, dispatcher, tracker, domain):

        menu = load_menu()

        dispatcher.utter_message(
            text=(
                "Estimated waiting time:\n"
                f"Delivery: "
                f"{menu['delivery']['estimated_time']}"
                f"\nDelivery fee: "
                f"RM{menu['delivery']['fee']:.2f}"
                f"\nSelf-pickup: "
                f"{menu['pickup']['estimated_time']}"
                "\nPickup fee: Free"
            )
        )

        return []


# ==========================================
# ACTION 13: CONFIRM ORDER
# ==========================================

class ActionConfirmOrder(Action):

    def name(self) -> Text:
        return "action_confirm_order"

    def run(self, dispatcher, tracker, domain):

        blocked = guard_checkout(dispatcher, tracker)
        if blocked:
            return blocked

        cart = get_cart(tracker)

        total = tracker.get_slot("total_price")

        order_type = tracker.get_slot("order_type")

        if (
            not cart
            or total is None
            or not tracker.get_slot(
                "awaiting_confirmation"
            )
        ):

            dispatcher.utter_message(
                response="utter_no_active_order"
            )

            return reset_order()

        dispatcher.utter_message(
            text=(
                "Your simulated order has been "
                "confirmed successfully!\n"
                f"Total amount: RM{total:.2f}\n"
                f"Order type: {order_type.title()}\n"
                "Thank you for ordering with MamakBot!"
            )
        )

        return reset_order()


# ==========================================
# ACTION 14: REJECT CONFIRMATION
# ==========================================

class ActionRejectConfirmation(Action):

    def name(self) -> Text:
        return "action_reject_confirmation"

    def run(self, dispatcher, tracker, domain):

        dispatcher.utter_message(
            response="utter_order_not_confirmed"
        )

        return [
            SlotSet("awaiting_confirmation", False),
            SlotSet("awaiting_more_items", True),
            SlotSet("total_price", None)
        ]


# ==========================================
# ACTION 15: CANCEL ORDER
# ==========================================

class ActionCancelOrder(Action):

    def name(self) -> Text:
        return "action_cancel_order"

    def run(self, dispatcher, tracker, domain):

        dispatcher.utter_message(
            response="utter_order_cancelled"
        )

        return reset_order()


# ==========================================
# ACTION 16: DYNAMIC CUSTOMIZATION QUESTION
# ==========================================

class ActionAskCustomization(Action):

    def name(self) -> Text:

        return (
            "action_ask_item_order_form_"
            "current_customization"
        )

    def run(self, dispatcher, tracker, domain):

        item = tracker.get_slot("current_item")

        category = get_category(item)

        name = (item or "your item").title()

        if category == "food":

            dispatcher.utter_message(
                text=(
                    f"What spice level would you "
                    f"prefer for {name}?\n"
                    "No spicy, mild, normal "
                    "or extra spicy."
                )
            )

        else:

            dispatcher.utter_message(
                text=(
                    f"What sugar level would you "
                    f"prefer for {name}?\n"
                    "No sugar, less sugar, normal "
                    "or extra sugar."
                )
            )

        return []


# ==========================================
# ACTION 17: ITEM ORDER FORM VALIDATION
# ==========================================

class ValidateItemOrderForm(FormValidationAction):

    def name(self) -> Text:
        return "validate_item_order_form"

    # --------------------------------------
    # EXTRACT CURRENT ITEM
    # --------------------------------------

    async def extract_current_item(
        self,
        dispatcher,
        tracker,
        domain
    ):

        if tracker.get_slot("requested_slot") != "current_item":
            return {}

        if latest_intent(tracker) in INTERRUPTION_INTENTS:
            return {}

        if latest_intent(tracker) == "customize_order":
            return {}

        items = extract_order_items(tracker)

        if items:

            item = items[0]

            return {
                "current_item": item["item"]
            }

        value = latest_text(tracker)

        value = re.sub(
            r"^(i want|i wan|i would like|"
            r"give me|add|also|nak)\s+",
            "",
            value,
            flags=re.IGNORECASE
        ).strip()

        return {
            "current_item": value
        }

    # --------------------------------------
    # VALIDATE CURRENT ITEM
    # --------------------------------------

    def validate_current_item(
        self,
        slot_value,
        dispatcher,
        tracker,
        domain
    ):

        item = resolve_item(slot_value)

        if not item:

            dispatcher.utter_message(
                response="utter_invalid_item"
            )

            return {
                "current_item": None,
                "current_category": None
            }

        if item != normalize(slot_value):

            dispatcher.utter_message(
                text=(
                    f"I understood that as "
                    f"{item.title()}. "
                    "Please review your order summary."
                )
            )

        return {
            "current_item": item,
            "current_category": get_category(item)
        }

    # --------------------------------------
    # EXTRACT QUANTITY
    # --------------------------------------

    async def extract_current_quantity(
        self,
        dispatcher,
        tracker,
        domain
    ):

        if tracker.get_slot("requested_slot") != "current_quantity":
            return {}

        intent = latest_intent(tracker)

        if (
            intent in INTERRUPTION_INTENTS
            or intent in ORDER_INTENTS
            or intent == "customize_order"
        ):
            return {}

        text = latest_text(tracker)

        # A valid preference is not an invalid quantity, even if NLU labels
        # the reply inform/deny rather than customize_order.
        if resolve_customization(text, get_category(tracker.get_slot("current_item"))):
            return {}

        # Never treat an additional food or drink
        # name as a quantity.
        if extract_order_items(tracker):
            return {}

        quantity = parse_quantity(text)

        if quantity is not None:

            return {
                "current_quantity": quantity
            }

        return {
            "current_quantity": text
        }

    # --------------------------------------
    # VALIDATE QUANTITY
    # --------------------------------------

    def validate_current_quantity(
        self,
        slot_value,
        dispatcher,
        tracker,
        domain
    ):

        quantity = parse_quantity(slot_value)

        if quantity is not None:

            return {
                "current_quantity": quantity
            }

        dispatcher.utter_message(
            response="utter_invalid_quantity"
        )

        return {
            "current_quantity": None
        }

    # --------------------------------------
    # EXTRACT CUSTOMIZATION
    # --------------------------------------

    async def extract_current_customization(
        self,
        dispatcher,
        tracker,
        domain
    ):

        requested = tracker.get_slot("requested_slot")
        if requested not in {"current_quantity", "current_customization"}:
            return {}

        intent = latest_intent(tracker)

        # A known customization reply must not become checkout just because
        # NLU confused "biasa sahaja" with "itu sahaja".
        if intent == "finish_order" and not targets_cart_customization(tracker):
            preference = resolve_customization(latest_text(tracker), get_category(
                tracker.get_slot("current_item")))
            if preference:
                return {"current_customization": preference}

        if (
            intent in INTERRUPTION_INTENTS
            or intent in ORDER_INTENTS
        ):
            return {}

        if targets_cart_customization(tracker):
            return {}

        category = get_category(
            tracker.get_slot("current_item")
        )

        # Preserve explicit negation ("tak nak pedas langsung") before the
        # generic deny -> normal default or a partially extracted entity.
        preference = resolve_customization(latest_text(tracker), category)
        if preference:
            return {"current_customization": preference}

        if intent == "deny" and requested == "current_customization":

            return {
                "current_customization": "normal"
            }

        entity_name = (
            "spice_level"
            if category == "food"
            else "sugar_level"
        )

        value = get_entity(tracker, entity_name)

        if value is None:
            value = latest_text(tracker)

        if requested == "current_quantity":
            # Do not clear a saved preference when the next turn is a number.
            preference = resolve_customization(value, category)
            return {"current_customization": preference} if preference else {}

        return {
            "current_customization": value
        }

    # --------------------------------------
    # VALIDATE CUSTOMIZATION
    # --------------------------------------

    def validate_current_customization(
        self,
        slot_value,
        dispatcher,
        tracker,
        domain
    ):

        category = get_category(
            tracker.get_slot("current_item")
        )

        customization = resolve_customization(
            slot_value,
            category
        )

        if customization:

            return {
                "current_customization": customization
            }

        dispatcher.utter_message(
            response="utter_invalid_customization"
        )

        return {
            "current_customization": None
        }


# ==========================================
# ACTION 18: CHECKOUT FORM VALIDATION
# ==========================================

def resolve_order_type(value):
    """Normalize a checkout choice without guessing from conflicting options."""
    text = normalize(value).replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[\u2010-\u2014]", "-", text)
    text = re.sub(r"\s+", " ", text).strip(" .!?，,")

    # A mention is not necessarily a choice. Ask again for uncertain or
    # negated replies instead of silently selecting the other order type.
    if re.search(
        r"\b(?:maybe|perhaps|either|both|or|atau|kot|mungkin|"
        r"not|no|don't|dont|won't|wont|can't|cant|cannot|"
        r"tak|tidak|bukan|jangan|taknak|belum|entah|"
        r"unsure|undecided|whichever)\b|\b(?:mana[ -]mana|dua[ -]dua)\b",
        text,
    ):
        return None

    patterns = {
        "pickup": (
            r"\b(?:pick[ -]*up|self pikup|take[ -]*away|collect(?:ion|ing)?|"
            r"ambil sendiri|datang(?: untuk)? ambil|ambil (?:di|kat) kedai)\b"
        ),
        "delivery": (
            r"\b(?:deliver(?:y|ed)?|delivry|dellivery|hantar(?:kan)?|penghantaran)\b|"
            r"\bsend (?:it|the order|my order|my food|the food) to\b"
        ),
    }
    choices = {choice for choice, pattern in patterns.items() if re.search(pattern, text)}
    if choices:
        return next(iter(choices)) if len(choices) == 1 else None

    # Keep existing short typo/alias support; fuzzy-match only the whole reply.
    if text == "deli":
        return "delivery"
    return correct_typo(text, ["delivery", "pickup"])


class ValidateCheckoutForm(FormValidationAction):

    def name(self) -> Text:
        return "validate_checkout_form"

    # --------------------------------------
    # DYNAMIC REQUIRED SLOTS
    # --------------------------------------

    async def required_slots(
        self,
        domain_slots: List[Text],
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict
    ) -> List[Text]:

        order_type = tracker.get_slot("order_type")

        if order_type == "delivery":

            return [
                "order_type",
                "location"
            ]

        return ["order_type"]

    # --------------------------------------
    # EXTRACT ORDER TYPE
    # --------------------------------------

    async def extract_order_type(
        self,
        dispatcher,
        tracker,
        domain
    ):

        if tracker.get_slot("requested_slot") != "order_type":
            return {}

        if latest_intent(tracker) in INTERRUPTION_INTENTS | ORDER_INTENTS:
            return {}

        # Preserve context such as "maybe" and "pickup or delivery" even
        # when NLU extracted only one canonical entity. Entity-only payloads
        # must also agree, rather than accepting the first entity blindly.
        value = latest_text(tracker).strip()
        if not value:
            value = " ".join(str(value) for value in
                             tracker.get_latest_entity_values("order_type"))

        return {
            "order_type": value
        }

    # --------------------------------------
    # VALIDATE ORDER TYPE
    # --------------------------------------

    def validate_order_type(
        self,
        slot_value,
        dispatcher,
        tracker,
        domain
    ):

        corrected = resolve_order_type(slot_value)

        if corrected:

            return {
                "order_type": corrected
            }

        dispatcher.utter_message(
            response="utter_invalid_order_type"
        )

        return {
            "order_type": None
        }

    # --------------------------------------
    # EXTRACT COMPLETE DELIVERY ADDRESS
    # --------------------------------------

    async def extract_location(
        self,
        dispatcher,
        tracker,
        domain
    ):

        if tracker.get_slot("requested_slot") != "location":
            return {}

        if latest_intent(tracker) in INTERRUPTION_INTENTS | ORDER_INTENTS:
            return {}

        # Preserve the complete message instead
        # of extracting only the town name.
        return {
            "location": latest_text(tracker)
        }

    # --------------------------------------
    # VALIDATE DELIVERY ADDRESS
    # --------------------------------------

    def validate_location(
        self,
        slot_value,
        dispatcher,
        tracker,
        domain
    ):

        location = str(slot_value or "").strip()

        location = re.sub(
            r"^(my address is|deliver to|"
            r"send it to|send my food to|"
            r"hantar ke|alamat saya(?: ialah| adalah)?)\b\s*[:,-]?\s*",
            "",
            location,
            flags=re.IGNORECASE
        ).strip()

        invalid_inputs = {
            "yes", "no", "okay", "ok",
            "hi", "hello", "delivery",
            "pickup", "none", "idk",
            "i don't know"
        }

        if (
            len(location) >= 3
            and any(
                char.isalpha() for char in location
            )
            and normalize(location)
            not in invalid_inputs
        ):

            return {
                "location": location
            }

        dispatcher.utter_message(
            response="utter_invalid_location"
        )

        return {
            "location": None
        }
