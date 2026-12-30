r"""Scenario 1 regressions using real Rasa SDK trackers and validation actions.

Run: .\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ordering_regressions.py -v
These tests exercise actions with supplied intents/entities, not trained NLU.
"""

import asyncio
import copy
from pathlib import Path
import unittest

import yaml
from rasa_sdk import Tracker
from rasa_sdk.executor import CollectingDispatcher

from actions.actions import (
    ActionAddToCart, ActionCalculateTotal, ActionCancelOrder, ActionCheckPrice,
    ActionConfirmOrder, ActionPrepareCheckout, ActionPrepareItem,
    ActionProcessPendingItems, ActionQueueItems, ActionShowMenu,
    ActionUpdateCustomization, ValidateCheckoutForm, ValidateItemOrderForm,
    extract_order_items, parse_quantity, resolve_customization, resolve_order_type,
)


DOMAIN = yaml.safe_load((Path(__file__).parents[1] / "domain.yml").read_text(encoding="utf-8"))


def tracker(text="", intent="inform", slots=None, entities=None, active=False):
    state = {"cart": [], "pending_items": [], "awaiting_more_items": False,
             "awaiting_confirmation": False}
    state.update(copy.deepcopy(slots or {}))
    return Tracker("regression", state,
                   {"text": text, "intent": {"name": intent}, "entities": entities or []},
                   [], False, None, {"name": "item_order_form"} if active else {},
                   "action_listen")


def entity(text, phrase, kind, value=None):
    start = text.index(phrase)
    return {"entity": kind, "value": value or phrase,
            "start": start, "end": start + len(phrase)}


def apply(t, events):
    for event in events:
        if event["event"] == "slot":
            t.slots[event["name"]] = event["value"]


def run_action(action, t):
    dispatcher = CollectingDispatcher()
    events = action.run(dispatcher, t, DOMAIN)
    apply(t, events)
    return events, dispatcher.messages


def validate(t):
    dispatcher = CollectingDispatcher()
    events = asyncio.run(ValidateItemOrderForm().run(dispatcher, t, DOMAIN))
    apply(t, events)
    return events, dispatcher.messages


def cart_item(name="nasi lemak ayam", customization="normal"):
    return {"item": name, "category": "food", "quantity": 2,
            "unit_price": 8.0, "customization": customization}


class QuantityTests(unittest.TestCase):
    def test_conversational_quantities(self):
        cases = {"one only": 1, "two only": 2, "just one": 1, "I want two": 2,
                 "satu je": 1, "dua sahaja": 2, "nak dua je": 2,
                 "two only lah": 2, "just one please": 1, "2 portions": 2,
                 "3 cups please": 3, "100": 100, "1.0": 1}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_quantity(text), expected)
                t = tracker(text, slots={"current_item": "roti canai",
                            "requested_slot": "current_quantity"}, active=True)
                validate(t)
                self.assertEqual(t.get_slot("current_quantity"), expected)

    def test_invalid_quantities_stay_missing(self):
        for text in ["0", "101", "-1", "1.5", "nan", "inf", "one two", "2 and 3", "mild please"]:
            with self.subTest(text=text):
                self.assertIsNone(parse_quantity(text))
        for text in ["0", "101", "-1", "1.5"]:
            t = tracker(text, slots={"current_item": "roti canai",
                        "requested_slot": "current_quantity"}, active=True)
            _, messages = validate(t)
            self.assertIsNone(t.get_slot("current_quantity"))
            self.assertTrue(any(m.get("response") == "utter_invalid_quantity" for m in messages))

    def test_quantities_before_and_after_items_with_and_without_entities(self):
        for text, name, expected in [
            ("two roti canai", "roti canai", 2),
            ("roti canai two", "roti canai", 2),
            ("nasi goreng 1", "nasi goreng", 1),
            ("nasi lemak satu", "nasi lemak", 1),
            ("dua nasi lemak", "nasi lemak", 2),
            ("teh tarik ten", "teh tarik", 10),
        ]:
            kind = "drink_item" if name == "teh tarik" else "food_item"
            for entities in [[], [entity(text, name, kind)]]:
                with self.subTest(text=text, entities=bool(entities)):
                    items = extract_order_items(tracker(text, entities=entities))
                    self.assertEqual(items[0]["quantity"], expected)

    def test_quantities_have_one_owner(self):
        cases = {
            "two roti canai and three nasi lemak": [2, 3],
            "roti canai two and nasi lemak three": [2, 3],
            "roti canai two dan tiga nasi lemak": [2, 3],
            "roti canai and two nasi lemak": [None, 2],
            "roti canai two and nasi lemak": [2, None],
            "roti canai 2 nasi lemak": [None, None],
            "2 roti canai 3": [None],
            "roti canai 101": [None],
            "roti canai -1": [None],
            "roti canai 1.5": [None],
        }
        for text, quantities in cases.items():
            with self.subTest(text=text):
                self.assertEqual([i["quantity"] for i in extract_order_items(tracker(text))], quantities)

    def test_entity_and_raw_number_are_not_counted_twice(self):
        text = "roti canai two and nasi lemak satu"
        entities = [entity(text, "roti canai", "food_item"),
                    entity(text, "two", "quantity"), entity(text, "satu", "quantity")]
        self.assertEqual([i["quantity"] for i in extract_order_items(tracker(text, entities=entities))], [2, 1])


class CustomizationTests(unittest.TestCase):
    def test_mild_aliases_and_category(self):
        for text in ["make it less spicy", "less spicy", "a little spicy", "kurang pedas",
                     "pedas sikit", "mild please", "kurang pedas lah"]:
            with self.subTest(text=text):
                self.assertEqual(resolve_customization(text, "food"), "mild")
                self.assertIsNone(resolve_customization(text, "drinks"))

    def test_early_customization_survives_quantity_reply(self):
        for text, item, preference in [("mild please", "nasi lemak", "mild"),
                                      ("kurang pedas", "roti canai", "mild"),
                                      ("less sugar", "teh tarik", "less sugar")]:
            with self.subTest(text=text):
                t = tracker(text, "customize_order", {"current_item": item,
                            "requested_slot": "current_quantity"}, active=True)
                validate(t)
                run_action(ActionUpdateCustomization(), t)
                self.assertEqual(t.get_slot("current_customization"), preference)
                self.assertIsNone(t.get_slot("current_quantity"))
                self.assertEqual(t.get_slot("requested_slot"), "current_quantity")
                t.latest_message = {"text": "two only", "intent": {"name": "inform"}, "entities": []}
                validate(t)
                self.assertEqual(t.get_slot("current_quantity"), 2)
                self.assertEqual(t.get_slot("current_customization"), preference)
                run_action(ActionAddToCart(), t)
                self.assertEqual(t.get_slot("cart")[0]["customization"], preference)

    def test_targeted_cart_edit_preserves_active_form(self):
        text = "change my nasi lemak ayam to mild please"
        for requested in ["current_item", "current_quantity", "current_customization"]:
            with self.subTest(requested=requested):
                slots = {"cart": [cart_item()], "current_item": "teh tarik",
                         "current_category": "drinks", "current_quantity": None,
                         "current_customization": "less sugar", "requested_slot": requested,
                         "pending_items": [{"item": "roti canai", "category": "food",
                                            "quantity": 3, "customization": "mild"}]}
                t = tracker(text, "customize_order", slots, active=True)
                validate(t)
                events, _ = run_action(ActionUpdateCustomization(), t)
                # Simulate form resumption on the same edit message.
                validate(t)
                self.assertEqual(t.get_slot("cart")[0]["customization"], "mild")
                for slot in ["current_item", "current_category", "current_quantity",
                             "current_customization", "requested_slot", "pending_items"]:
                    self.assertEqual(t.get_slot(slot), slots[slot])
                self.assertEqual(t.active_loop, {"name": "item_order_form"})
                self.assertFalse(t.get_slot("awaiting_more_items"))
                self.assertFalse(any(e.get("name") == "pending_items" for e in events))

    def test_ambiguous_edit_asks_without_modifying_state(self):
        cases = [([cart_item(), cart_item(customization="extra spicy")],
                  "change my nasi lemak ayam to mild please"),
                 ([cart_item(), cart_item("nasi goreng")], "change my food to mild")]
        for cart, text in cases:
            with self.subTest(text=text):
                t = tracker(text, "customize_order", {"cart": cart,
                            "current_item": "teh tarik", "requested_slot": "current_quantity"}, active=True)
                before = copy.deepcopy(t.slots)
                validate(t)
                events, messages = run_action(ActionUpdateCustomization(), t)
                self.assertEqual(t.slots, before)
                self.assertEqual(events, [])
                self.assertIn("Please specify", messages[0]["text"])

    def test_named_missing_item_does_not_change_cart(self):
        t = tracker("change roti canai to mild", "customize_order",
                    {"cart": [cart_item()], "current_item": "teh tarik"}, active=True)
        events, _ = run_action(ActionUpdateCustomization(), t)
        self.assertEqual(events, [])
        self.assertEqual(t.get_slot("cart")[0]["customization"], "normal")

    def test_existing_outside_form_edit_and_no_customization(self):
        t = tracker("make nasi lemak ayam less spicy", "customize_order", {"cart": [cart_item()]})
        run_action(ActionUpdateCustomization(), t)
        self.assertEqual(t.get_slot("cart")[0]["customization"], "mild")
        self.assertTrue(t.get_slot("awaiting_more_items"))
        t = tracker("no thanks", "deny", {"current_item": "nasi lemak",
                    "requested_slot": "current_customization"}, active=True)
        validate(t)
        self.assertEqual(t.get_slot("current_customization"), "normal")


class QueueAndCheckoutTests(unittest.TestCase):
    def test_initial_pending_items_keep_quantity_and_customization(self):
        text = "two roti canai mild and nasi lemak satu kurang pedas and teh tarik dua less sugar"
        for entities in [[], [entity(text, "roti canai", "food_item"),
                             entity(text, "nasi lemak", "food_item"),
                             entity(text, "kurang pedas", "spice_level", "mild"),
                             entity(text, "teh tarik", "drink_item"),
                             entity(text, "less sugar", "sugar_level")]]:
            with self.subTest(entities=bool(entities)):
                t = tracker(text, "order_food_and_drink", entities=entities)
                run_action(ActionPrepareItem(), t)
                self.assertEqual(t.get_slot("current_quantity"), 2)
                self.assertEqual(t.get_slot("current_customization"), "mild")
                self.assertEqual([(i["item"], i["quantity"], i["customization"])
                                  for i in t.get_slot("pending_items")],
                                 [("nasi lemak", 1, "mild"), ("teh tarik", 2, "less sugar")])
                for expected in ["nasi lemak", "teh tarik"]:
                    run_action(ActionAddToCart(), t)
                    events, _ = run_action(ActionProcessPendingItems(), t)
                    self.assertEqual(t.get_slot("current_item"), expected)
                    self.assertTrue(any(e["event"] == "followup" and e["name"] == "item_order_form"
                                        for e in events))
                run_action(ActionAddToCart(), t)
                run_action(ActionProcessPendingItems(), t)
                self.assertTrue(t.get_slot("awaiting_more_items"))
                self.assertEqual([i["quantity"] for i in t.get_slot("cart")], [2, 1, 2])

    def test_additional_item_preserves_current_and_fifo(self):
        pending = [{"item": "teh tarik", "category": "drinks", "quantity": 1,
                    "customization": "less sugar"}]
        t = tracker("add nasi lemak dua pedas sikit", "add_item",
                    {"current_item": "roti canai", "current_quantity": None,
                     "requested_slot": "current_quantity", "pending_items": pending}, active=True)
        validate(t)
        run_action(ActionQueueItems(), t)
        self.assertEqual(t.get_slot("current_item"), "roti canai")
        self.assertIsNone(t.get_slot("current_quantity"))
        self.assertEqual(t.get_slot("pending_items")[0], pending[0])
        self.assertEqual(t.get_slot("pending_items")[1],
                         {"item": "nasi lemak", "category": "food", "quantity": 2, "customization": "mild"})

    def test_cart_merge_and_checkout_totals_and_reset(self):
        for order_type, expected in [("pickup", 32.0), ("delivery", 35.0)]:
            with self.subTest(order_type=order_type):
                t = tracker(slots={"cart": [cart_item()], "current_item": "nasi lemak ayam",
                                   "current_quantity": 2, "current_customization": "normal"})
                run_action(ActionAddToCart(), t)
                self.assertEqual(len(t.get_slot("cart")), 1)
                self.assertEqual(t.get_slot("cart")[0]["quantity"], 4)
                run_action(ActionPrepareCheckout(), t)
                t.slots.update(order_type=order_type, location="12 Jalan UPM, Serdang")
                required = asyncio.run(ValidateCheckoutForm().required_slots(
                    ["order_type", "location"], CollectingDispatcher(), t, DOMAIN))
                self.assertEqual(required, ["order_type", "location"] if order_type == "delivery" else ["order_type"])
                run_action(ActionCalculateTotal(), t)
                self.assertEqual(t.get_slot("total_price"), expected)
                self.assertTrue(t.get_slot("awaiting_confirmation"))
                run_action(ActionConfirmOrder(), t)
                self.assertEqual(t.get_slot("cart"), [])
                self.assertFalse(t.get_slot("awaiting_confirmation"))

    def test_menu_price_and_cancel_remain_available(self):
        t = tracker("roti canai", "check_price")
        _, messages = run_action(ActionCheckPrice(), t)
        self.assertIn("RM1.50", messages[0]["text"])
        _, messages = run_action(ActionShowMenu(), t)
        self.assertIn("BEVERAGE MENU", messages[0]["text"])
        t.slots.update(cart=[cart_item()], current_item="roti canai", pending_items=[cart_item()])
        run_action(ActionCancelOrder(), t)
        self.assertEqual(t.get_slot("cart"), [])
        self.assertEqual(t.get_slot("pending_items"), [])
        self.assertIsNone(t.get_slot("current_item"))


class CheckoutLanguageTests(unittest.TestCase):
    PICKUP_PHRASES = [
        "pick up", "I’ll pick up the order myself", "I'll pick up the order myself",
        "I’ll collect it myself", "I'll collect it myself", "saya ambil sendiri",
        "nanti saya collect", "saya datang ambil nanti", "ambil kat kedai lah",
        "collection please", "I'm collecting it myself", "self pickup je lah",
        "  PICK UP please!  ", "self-pickup", "self pickup", "self pikup",
        "takeaway", "take away", "collect", "pickup",
    ]
    DELIVERY_PHRASES = [
        "deliver it to my house", "hantar ke rumah saya", "delivery please",
        "please have it delivered to my home", "send it to my house please",
        "send my food to my house", "tolong hantarkan makanan ke rumah",
        "saya nak penghantaran", "delivery lah boss", "boleh deliver ke rumah saya please",
        "delivery", "deliver", "delivry", "dellivery", "deli",
    ]

    def test_natural_phrases_with_and_without_entity_extraction(self):
        for expected, phrases in [("pickup", self.PICKUP_PHRASES),
                                  ("delivery", self.DELIVERY_PHRASES)]:
            for text in phrases:
                for entities in [[], [{"entity": "order_type", "value": expected}]]:
                    with self.subTest(text=text, entity=bool(entities)):
                        self.assertEqual(resolve_order_type(text), expected)
                        t = tracker(text, slots={"requested_slot": "order_type", "cart": [cart_item()]},
                                    entities=entities)
                        t.active_loop = {"name": "checkout_form"}
                        dispatcher = CollectingDispatcher()
                        events = asyncio.run(ValidateCheckoutForm().run(dispatcher, t, DOMAIN))
                        apply(t, events)
                        self.assertEqual(t.get_slot("order_type"), expected)
                        self.assertIsNone(t.get_slot("location"))
                        self.assertFalse(dispatcher.messages)

    def test_ambiguity_and_negation_cannot_be_hidden_by_first_entity(self):
        phrases = ["pickup or delivery", "delivery / pickup", "either pickup or delivery",
                   "ambil sendiri atau hantar", "pickup ke delivery", "maybe pickup",
                   "perhaps delivery", "delivery kot", "mungkin hantar",
                   "not sure about delivery", "tak pasti nak pickup", "belum pasti nak delivery",
                   "I don't want pickup", "I don’t want delivery", "jangan hantar",
                   "no delivery", "yes", "home", "whatever", ""]
        for text in phrases:
            # Even a confidently extracted single option must not erase context.
            for entities in [[], [{"entity": "order_type", "value": "pickup"}]]:
                if not text and entities:
                    continue  # Entity-only payloads are tested separately.
                with self.subTest(text=text, entity=bool(entities)):
                    t = tracker(text, slots={"requested_slot": "order_type"}, entities=entities)
                    t.active_loop = {"name": "checkout_form"}
                    dispatcher = CollectingDispatcher()
                    events = asyncio.run(ValidateCheckoutForm().run(dispatcher, t, DOMAIN))
                    apply(t, events)
                    self.assertIsNone(t.get_slot("order_type"))
                    self.assertTrue(any(m.get("response") == "utter_invalid_order_type"
                                        for m in dispatcher.messages))

    def test_entity_only_payloads_require_agreement(self):
        for values, expected in [(["pickup"], "pickup"), (["delivery"], "delivery"),
                                 (["pickup", "pickup"], "pickup"),
                                 (["pickup", "delivery"], None)]:
            with self.subTest(values=values):
                t = tracker(entities=[{"entity": "order_type", "value": value} for value in values],
                            slots={"requested_slot": "order_type"})
                events = asyncio.run(ValidateCheckoutForm().run(CollectingDispatcher(), t, DOMAIN))
                apply(t, events)
                self.assertEqual(t.get_slot("order_type"), expected)

    def test_order_type_is_not_extracted_during_address_or_interruptions(self):
        validator = ValidateCheckoutForm()
        for intent, requested in [("inform", "location"), ("check_delivery", "order_type"),
                                  ("cancel_order", "order_type"), ("check_price", "order_type")]:
            with self.subTest(intent=intent, requested=requested):
                t = tracker("deliver it to my house", intent, {"requested_slot": requested})
                result = asyncio.run(validator.extract_order_type(CollectingDispatcher(), t, DOMAIN))
                self.assertEqual(result, {})

    def test_core_checkout_requests_address_or_completes_pickup(self):
        from rasa.core.actions.forms import FormAction
        from rasa.core.channels.channel import CollectingOutputChannel
        from rasa.core.nlg import TemplatedNaturalLanguageGenerator
        from rasa.shared.core.domain import Domain
        from rasa.shared.core.events import ActiveLoop, ActionExecuted, SlotSet, UserUttered, deserialise_events
        from rasa.shared.core.trackers import DialogueStateTracker
        from unittest.mock import patch

        async def local_validation(remote_action, output, nlg, core, domain):
            self.assertEqual(remote_action.name(), "validate_checkout_form")
            state = core.current_state()
            state["events"] = [event.as_dict() for event in core.events]
            events = await ValidateCheckoutForm().run(CollectingDispatcher(), Tracker.from_dict(state), DOMAIN)
            return deserialise_events(events)

        domain = Domain.from_dict(DOMAIN)
        for text, expected in [("I’ll pick up the order myself", "pickup"),
                               ("saya ambil sendiri", "pickup"),
                               ("deliver it to my house", "delivery"),
                               ("hantar ke rumah saya", "delivery"),
                               ("pickup or delivery", None)]:
            with self.subTest(text=text):
                core = DialogueStateTracker.from_events("checkout-regression", [
                    ActiveLoop("checkout_form"), SlotSet("cart", [cart_item()]),
                    SlotSet("requested_slot", "order_type"), ActionExecuted("action_listen"),
                    UserUttered(text=text, intent={"name": "inform"}),
                ], slots=domain.slots)
                output = CollectingOutputChannel()
                nlg = TemplatedNaturalLanguageGenerator(domain.responses)
                form = FormAction("checkout_form", None)
                with patch("rasa.core.actions.forms.RemoteAction.run", new=local_validation):
                    events = asyncio.run(form.run(output, nlg, core, domain))
                    for event in events:
                        core.update(event)
                    self.assertEqual(core.get_slot("order_type"), expected)
                    self.assertIsNone(core.get_slot("location"))
                    if expected is None:
                        self.assertEqual(core.get_slot("requested_slot"), "order_type")
                        self.assertEqual(core.active_loop_name, "checkout_form")
                        continue
                    if expected == "delivery":
                        self.assertEqual(core.get_slot("requested_slot"), "location")
                        self.assertEqual(core.active_loop_name, "checkout_form")
                        self.assertTrue(any("full delivery address" in getattr(e, "text", "")
                                            for e in events if getattr(e, "text", None)))
                        core.update(ActionExecuted("action_listen"))
                        core.update(UserUttered(text="hantar ke 12 Jalan UPM, Serdang",
                                                intent={"name": "inform"}))
                        events = asyncio.run(form.run(output, nlg, core, domain))
                        for event in events:
                            core.update(event)
                        self.assertEqual(core.get_slot("location"), "12 Jalan UPM, Serdang")
                    self.assertIsNone(core.active_loop_name)
                    self.assertIsNone(core.get_slot("requested_slot"))
                    state = core.current_state()
                    state["events"] = [event.as_dict() for event in core.events]
                    t = Tracker.from_dict(state)
                    run_action(ActionCalculateTotal(), t)
                    self.assertEqual(t.get_slot("total_price"), 19.0 if expected == "delivery" else 16.0)
                    self.assertTrue(t.get_slot("awaiting_confirmation"))


class FormResumptionTests(unittest.TestCase):
    def test_rasa_form_asks_for_quantity_after_customization_action(self):
        # Exercise Rasa Core's actual form and response generation, without an
        # HTTP action server or a trained intent classifier.
        from rasa.core.actions.forms import FormAction
        from rasa.core.channels.channel import CollectingOutputChannel
        from rasa.core.nlg import TemplatedNaturalLanguageGenerator
        from rasa.shared.core.domain import Domain
        from rasa.shared.core.events import ActiveLoop, ActionExecuted, SlotSet, UserUttered
        from rasa.shared.core.events import deserialise_events
        from rasa.shared.core.trackers import DialogueStateTracker
        from unittest.mock import patch

        async def local_validation(remote_action, output, nlg, core, domain):
            # Replace only the HTTP transport; execute the real SDK validator.
            self.assertEqual(remote_action.name(), "validate_item_order_form")
            state = core.current_state()
            state["events"] = [event.as_dict() for event in core.events]
            sdk_tracker = Tracker.from_dict(state)
            events = await ValidateItemOrderForm().run(CollectingDispatcher(), sdk_tracker, DOMAIN)
            return deserialise_events(events)

        domain = Domain.from_dict(DOMAIN)
        for text in ["mild please", "change my nasi lemak ayam to mild please",
                     "change my food to mild"]:
            with self.subTest(text=text):
                t = tracker(text, "customize_order", {
                    "cart": [cart_item(), cart_item("nasi goreng")],
                    "current_item": "roti canai", "current_quantity": None,
                    "requested_slot": "current_quantity",
                }, active=True)
                validate(t)
                run_action(ActionUpdateCustomization(), t)
                core = DialogueStateTracker.from_events("form-regression", [
                    ActiveLoop("item_order_form"),
                    UserUttered(text=text, intent={"name": "customize_order"}),
                    ActionExecuted("action_update_customization"),
                    *[SlotSet(key, value) for key, value in t.slots.items()],
                ], slots=domain.slots)
                output = CollectingOutputChannel()
                nlg = TemplatedNaturalLanguageGenerator(domain.responses)
                with patch("rasa.core.actions.forms.RemoteAction.run", new=local_validation):
                    events = asyncio.run(FormAction("item_order_form", None).run(output, nlg, core, domain))
                for event in events:
                    core.update(event)
                self.assertEqual(core.get_slot("requested_slot"), "current_quantity")
                self.assertEqual(core.active_loop_name, "item_order_form")
                self.assertEqual(core.get_slot("current_item"), "roti canai")
                self.assertTrue(any("How many" in event.text for event in events
                                    if getattr(event, "text", None)))


if __name__ == "__main__":
    unittest.main()
