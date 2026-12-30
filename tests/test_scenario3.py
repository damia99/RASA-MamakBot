"""Manglish action regressions; trained dialogue tests live in test_scenario2."""

import copy
import unittest

from actions import actions as bot
from test_ordering_regressions import tracker, run_action, validate, cart_item, entity


PREFERENCES = {
    "Sambal extra pedas ya": "extra spicy",
    "pedas lebih sikit boss": "extra spicy",
    "kurang pedas ya": "mild",
    "tak nak pedas langsung": "no spicy",
    "biasa je boss": "normal",
    "sambalnya extra pedas boss": "extra spicy",
    "kuah tak nak pedas langsung ya": "no spicy",
    "pedas lebih sikit lah": "extra spicy",
    "kurang pedas je boss": "mild",
}


class ManglishActionTests(unittest.TestCase):
    def test_customization_phrases_and_food_drink_boundaries(self):
        for text, expected in PREFERENCES.items():
            with self.subTest(text=text):
                self.assertEqual(bot.resolve_customization(text, "food"), expected)
                self.assertEqual(bot.find_customization(text, "food"), expected)
                if expected != "normal":
                    self.assertIsNone(bot.resolve_customization(text, "drinks"))
                    self.assertIsNone(bot.find_customization(text, "drinks"))

    def test_early_customization_waits_for_quantity_and_survives_it(self):
        for text, expected in PREFERENCES.items():
            for intent in ["customize_order", "inform", "deny"]:
                with self.subTest(text=text, intent=intent):
                    t = tracker(text, intent, {"current_item": "nasi lemak ayam",
                                "current_category": "food", "current_quantity": None,
                                "current_customization": None, "requested_slot": "current_quantity"}, active=True)
                    _, messages = validate(t)
                    self.assertEqual(t.get_slot("current_customization"), expected)
                    self.assertIsNone(t.get_slot("current_quantity"))
                    self.assertEqual(t.get_slot("requested_slot"), "current_quantity")
                    self.assertEqual(t.get_slot("cart"), [])
                    self.assertFalse(any(m.get("response") == "utter_invalid_quantity" for m in messages))
                    t.latest_message = {"text": "two only", "intent": {"name": "inform"}, "entities": []}
                    validate(t)
                    self.assertEqual(t.get_slot("current_quantity"), 2)
                    self.assertEqual(t.get_slot("current_customization"), expected)
                    self.assertEqual(t.get_slot("cart"), [])
                    run_action(bot.ActionAddToCart(), t)
                    self.assertEqual(t.get_slot("cart")[0]["customization"], expected)

    def test_explicit_no_spice_beats_deny_and_partial_entity(self):
        for intent in ["deny", "customize_order", "inform"]:
            with self.subTest(intent=intent):
                t = tracker("tak nak pedas langsung", intent,
                            {"current_item": "nasi lemak ayam", "current_quantity": 1,
                             "requested_slot": "current_customization"},
                            entities=[{"entity": "spice_level", "value": "tak"}], active=True)
                validate(t)
                self.assertEqual(t.get_slot("current_customization"), "no spicy")
        # A plain refusal of customization still means normal.
        t = tracker("no thanks", "deny", {"current_item": "nasi lemak ayam",
                    "requested_slot": "current_customization"}, active=True)
        validate(t)
        self.assertEqual(t.get_slot("current_customization"), "normal")

    def test_suffix_quantity_survives_fifo_and_current_item_is_untouched(self):
        text = "Tambah roti canai dua"
        for entities in [[], [entity(text, "roti canai", "food_item"), entity(text, "dua", "quantity")]]:
            with self.subTest(entities=bool(entities)):
                pending = [{"item": "teh tarik", "category": "drinks", "quantity": 1,
                            "customization": "less sugar"}]
                t = tracker(text, "add_item", {"cart": [cart_item()], "current_item": "nasi lemak ayam",
                            "current_quantity": None, "current_customization": "extra spicy",
                            "requested_slot": "current_quantity", "pending_items": pending}, entities=entities, active=True)
                validate(t)
                run_action(bot.ActionQueueItems(), t)
                self.assertEqual(t.get_slot("current_item"), "nasi lemak ayam")
                self.assertIsNone(t.get_slot("current_quantity"))
                self.assertEqual(t.get_slot("current_customization"), "extra spicy")
                self.assertEqual(t.get_slot("cart"), [cart_item()])
                self.assertEqual(t.get_slot("pending_items")[0], pending[0])
                self.assertEqual(t.get_slot("pending_items")[1]["quantity"], 2)
                run_action(bot.ActionProcessPendingItems(), t)
                self.assertEqual(t.get_slot("current_item"), "teh tarik")
                run_action(bot.ActionProcessPendingItems(), t)
                self.assertEqual(t.get_slot("current_item"), "roti canai")
                self.assertEqual(t.get_slot("current_quantity"), 2)

    def test_price_inquiry_does_not_create_or_change_order_state(self):
        for active in [False, True]:
            with self.subTest(active=active):
                t = tracker("Nasi lemak ayam berapa ya?", "check_price", {
                    "cart": [cart_item()], "pending_items": [], "current_item": "teh tarik",
                    "current_quantity": None, "current_customization": "less sugar",
                    "requested_slot": "current_quantity"}, active=active)
                before = copy.deepcopy(t.slots)
                validate(t)
                events, messages = run_action(bot.ActionCheckPrice(), t)
                self.assertEqual(events, [])
                self.assertEqual(t.slots, before)
                self.assertIn("RM8.00", messages[0]["text"])

    def test_legitimate_repeat_orders_merge_or_keep_separate_preferences(self):
        t = tracker(slots={"cart": [cart_item(customization="extra spicy")]})
        for preference in ["extra spicy", "no spicy"]:
            t.latest_message = {"text": "add nasi lemak ayam satu", "intent": {"name": "add_item"}, "entities": []}
            run_action(bot.ActionPrepareItem(), t)
            t.slots["current_customization"] = preference
            run_action(bot.ActionAddToCart(), t)
        self.assertEqual([(item["quantity"], item["customization"]) for item in t.get_slot("cart")],
                         [(3, "extra spicy"), (1, "no spicy")])


if __name__ == "__main__":
    unittest.main()
