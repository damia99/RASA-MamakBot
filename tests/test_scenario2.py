"""Malay/Manglish regressions. Set MAMAKBOT_TEST_MODEL for trained NLU/dialogue.

The model tests execute real policies, forms, validators and actions locally;
only the HTTP action-server transport is replaced. No live chat is modified.
"""

import asyncio
import copy
import inspect
import os
import unittest
from unittest.mock import patch

from rasa_sdk import Tracker
from rasa_sdk.executor import CollectingDispatcher
from actions import actions as bot
from test_ordering_regressions import DOMAIN, tracker, apply, run_action, validate, cart_item


SUPPLIED_CASES = [
    ("Assalamualaikum, boleh tengok menu?", "view_menu"),
    ("Salam, ada menu?", "view_menu"),
    ("Boss, boleh tengok menu?", "view_menu"),
    ("Biasa sahaja", "customize_order"),
    ("biasa je", "customize_order"),
    ("macam biasa", "customize_order"),
    ("normal sahaja", "customize_order"),
    ("Saya nak penghantaran ke rumah", "inform"),
    ("Hantar ke rumah saya", "inform"),
    ("Nak penghantaran", "inform"),
    ("Ya, saya nak sahkan pesanan", "affirm"),
    ("Itu sahaja pesanan saya", "finish_order"),
]
# These sentences must remain outside the training examples.
UNSEEN_CASES = [
    ("Salam boss, boleh saya tengok menu minuman?", "view_menu"),
    ("Assalamualaikum, saya nak lihat menu dulu", "view_menu"),
    ("Biasa je lah boss", "customize_order"),
    ("Buatkan macam biasa sahaja", "customize_order"),
    ("Normal saja boss", "customize_order"),
    ("Saya mahu penghantaran ke rumah saya", "inform"),
    ("Tolong hantar pesanan ini ke rumah saya", "inform"),
    ("Ya betul, sahkan pesanan ini", "affirm"),
    ("Pesanan ini betul, saya setuju", "affirm"),
    ("Itu sahaja untuk saya, tak nak tambah lagi", "finish_order"),
    ("Cukup dah boss, teruskan ke pembayaran", "finish_order"),
    ("Boleh tambah satu roti telur lagi?", "add_item"),
    ("Alamat saya ialah No. 21, Jalan Anggerik 3/2, Taman Harmoni, 40150 Shah Alam, Selangor", "inform"),
    ("Tak perlu tambah apa-apa, saya dah selesai", "finish_order"),
    ("Saya tak mahu tambah apa pun, cukup pesanan ini", "finish_order"),
]

SCENARIO1_NLU_CASES = [
    ("make it less spicy", "customize_order"),
    ("change my nasi lemak ayam to mild please", "customize_order"),
    ("one only", "inform"),
    ("I want two", "inform"),
    ("satu je", "inform"),
    ("two roti canai", "order_food"),
    ("roti canai two", "order_food"),
    ("I want nasi lemak and teh tarik", "order_food_and_drink"),
    ("I\u2019ll pick up the order myself", "inform"),
]

SCENARIO3_CASES = [
    ("Nasi lemak ayam berapa ya?", "check_price"),
    ("Sambal extra pedas ya", "customize_order"),
    ("pedas lebih sikit boss", "customize_order"),
    ("kurang pedas ya", "customize_order"),
    ("tak nak pedas langsung", "customize_order"),
    ("biasa je boss", "customize_order"),
    ("Tambah roti canai dua", "add_item"),
]
SCENARIO3_UNSEEN = [
    ("Roti canai how much ya boss?", "check_price"),
    ("Teh tarik harga berapa boss?", "check_price"),
    ("Maggi goreng berapa satu boss?", "check_price"),
    ("sambalnya extra pedas boss", "customize_order"),
    ("kuah tak nak pedas langsung ya", "customize_order"),
    ("pedas lebih sikit lah", "customize_order"),
    ("kurang pedas je boss", "customize_order"),
    ("Tambah teh tarik dua boss", "add_item"),
]


class MalayActionTests(unittest.TestCase):
    def test_normal_preferences_for_food_and_drinks_even_if_intent_is_wrong(self):
        phrases = ["Biasa sahaja", "biasa je", "macam biasa", "normal sahaja",
                   "Biasa je lah boss", "Buatkan macam biasa sahaja", "Normal saja boss"]
        for text in phrases:
            for item in ["nasi lemak", "teh tarik"]:
                for intent in ["customize_order", "inform", "finish_order"]:
                    with self.subTest(text=text, item=item, intent=intent):
                        t = tracker(text, intent, {"current_item": item, "current_quantity": 1,
                                    "requested_slot": "current_customization", "cart": [cart_item()]}, active=True)
                        validate(t)
                        self.assertEqual(t.get_slot("current_customization"), "normal")
                        self.assertEqual(t.get_slot("current_item"), item)
                        self.assertEqual(t.get_slot("cart"), [cart_item()])

    def test_checkout_guards_preserve_unfinished_items_and_queue(self):
        for action in [bot.ActionPrepareCheckout(), bot.ActionCalculateTotal(), bot.ActionConfirmOrder()]:
            for missing in ["current_item", "current_quantity", "current_customization"]:
                with self.subTest(action=action.name(), missing=missing):
                    state = {"cart": [cart_item()], "current_item": "teh tarik",
                             "current_quantity": 1, "current_customization": "normal",
                             "pending_items": [{"item": "roti canai", "category": "food",
                                                "quantity": 2, "customization": "mild"}],
                             "requested_slot": missing, "order_type": "delivery"}
                    state[missing] = None
                    t = tracker("Itu sahaja pesanan saya", "finish_order", state, active=True)
                    before = copy.deepcopy(t.slots)
                    events, messages = run_action(action, t)
                    self.assertEqual(t.slots, before)
                    self.assertEqual(events[-1]["name"], "item_order_form")
                    self.assertEqual(messages[0]["response"], "utter_finish_current_item")

    def test_pending_only_checkout_is_not_summarized_or_cleared(self):
        t = tracker(slots={"cart": [cart_item()], "pending_items": [cart_item("roti canai")]})
        events, _ = run_action(bot.ActionPrepareCheckout(), t)
        self.assertEqual(events[-1]["name"], "action_process_pending_items")
        self.assertEqual(len(t.get_slot("cart")), 1)
        self.assertEqual(len(t.get_slot("pending_items")), 1)

    def test_checkout_additions_preserve_details_and_resume_after_entire_fifo(self):
        for order_type, address in [(None, None), ("pickup", None), ("delivery", None),
                                    ("delivery", "No. 21, Jalan Anggerik, Shah Alam")]:
            with self.subTest(order_type=order_type, address=address):
                t = tracker("tambah dua roti canai biasa dan teh tarik satu kurang manis", "add_item",
                            {"cart": [cart_item()], "order_type": order_type, "location": address,
                             "requested_slot": "location" if order_type == "delivery" else "order_type"})
                t.active_loop = {"name": "checkout_form"}
                for extract in [bot.ValidateCheckoutForm().extract_order_type,
                                bot.ValidateCheckoutForm().extract_location]:
                    self.assertEqual(asyncio.run(extract(CollectingDispatcher(), t, DOMAIN)), {})
                run_action(bot.ActionPauseCheckout(), t)
                t.active_loop = {}
                t.slots["requested_slot"] = None
                run_action(bot.ActionPrepareItem(), t)
                self.assertEqual(t.get_slot("cart"), [cart_item()])
                self.assertEqual(t.get_slot("current_quantity"), 2)
                self.assertEqual(t.get_slot("current_customization"), "normal")
                run_action(bot.ActionAddToCart(), t)
                events, _ = run_action(bot.ActionProcessPendingItems(), t)
                self.assertEqual(events[-1]["name"], "item_order_form")
                self.assertTrue(t.get_slot("resume_checkout"))
                self.assertEqual(t.get_slot("current_item"), "teh tarik")
                self.assertEqual(t.get_slot("current_customization"), "less sugar")
                run_action(bot.ActionAddToCart(), t)
                events, _ = run_action(bot.ActionProcessPendingItems(), t)
                self.assertEqual(events[-1]["name"], "checkout_form")
                self.assertFalse(t.get_slot("resume_checkout"))
                self.assertEqual(t.get_slot("order_type"), order_type)
                self.assertEqual(t.get_slot("location"), address)
                self.assertEqual([i["item"] for i in t.get_slot("cart")],
                                 ["nasi lemak ayam", "roti canai", "teh tarik"])

    def test_cancel_clears_checkout_resumption(self):
        t = tracker(slots={"resume_checkout": True, "cart": [cart_item()]})
        run_action(bot.ActionCancelOrder(), t)
        self.assertFalse(t.get_slot("resume_checkout"))
        self.assertEqual(t.get_slot("cart"), [])

    def test_natural_addresses_preserve_house_unit_street_postcode(self):
        address = "No. 21A, Blok C, Unit 3-12, Jalan Anggerik 3/2, Taman Harmoni, 40150 Shah Alam, Selangor"
        for prefix in ["", "Alamat saya ", "Alamat saya: ", "alamat saya ialah ", "Alamat saya adalah ", "hantar ke "]:
            with self.subTest(prefix=prefix):
                t = tracker(prefix + address, slots={"requested_slot": "location", "order_type": "delivery"},
                            entities=[{"entity": "location", "value": "Shah Alam"},
                                      {"entity": "quantity", "value": "3/2"}])
                t.active_loop = {"name": "checkout_form"}
                events = asyncio.run(bot.ValidateCheckoutForm().run(CollectingDispatcher(), t, DOMAIN))
                apply(t, events)
                self.assertEqual(t.get_slot("location"), address)
        t = tracker("Alamat saya", slots={"requested_slot": "location", "order_type": "delivery"})
        events = asyncio.run(bot.ValidateCheckoutForm().run(CollectingDispatcher(), t, DOMAIN))
        apply(t, events)
        self.assertIsNone(t.get_slot("location"))

    def test_malay_delivery_paraphrases(self):
        for text in ["Saya nak penghantaran ke rumah", "Hantar ke rumah saya", "Nak penghantaran",
                     "Saya mahu penghantaran ke rumah saya", "Tolong hantar pesanan ini ke rumah saya"]:
            with self.subTest(text=text):
                self.assertEqual(bot.resolve_order_type(text), "delivery")


@unittest.skipUnless(os.environ.get("MAMAKBOT_TEST_MODEL"), "Set MAMAKBOT_TEST_MODEL for trained-model tests")
class MalayModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rasa.core.agent import Agent
        cls.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(cls.loop)
        async def load():
            return Agent.load(os.environ["MAMAKBOT_TEST_MODEL"])
        cls.agent = cls.loop.run_until_complete(load())

    @classmethod
    def tearDownClass(cls):
        cls.loop.close()
        asyncio.set_event_loop(None)

    def test_supplied_and_unseen_intent_predictions(self):
        from rasa.shared.nlu.training_data.loading import load_data
        trained_texts = {example.get("text").casefold() for example in load_data("data/nlu.yml").training_examples}
        for text, expected in UNSEEN_CASES + SCENARIO3_UNSEEN:
            self.assertNotIn(text.casefold(), trained_texts, "Holdout phrase leaked into training")
        for text, expected in SUPPLIED_CASES + UNSEEN_CASES + SCENARIO1_NLU_CASES + SCENARIO3_CASES + SCENARIO3_UNSEEN:
            with self.subTest(text=text):
                parsed = self.loop.run_until_complete(self.agent.parse_message(text))
                print(f"NLU {parsed['intent']['name']} ({parsed['intent']['confidence']:.3f}): {text}", flush=True)
                self.assertEqual(parsed["intent"]["name"], expected)

    async def local_action(self, remote, output, nlg, core, domain):
        from rasa.shared.core.events import deserialise_events
        actions = {cls().name(): cls() for _, cls in inspect.getmembers(bot, inspect.isclass)
                   if cls.__module__ == bot.__name__ and issubclass(cls, bot.Action)}
        self.assertIn(remote.name(), actions)
        state = core.current_state()
        state["events"] = [event.as_dict() for event in core.events]
        dispatcher = CollectingDispatcher()
        events = actions[remote.name()].run(dispatcher, Tracker.from_dict(state), domain.as_dict())
        if inspect.isawaitable(events):
            events = await events
        responses = await remote._utter_responses(dispatcher.messages, output, nlg, core)
        return responses + deserialise_events(events)

    async def say(self, sender, text):
        responses = await self.agent.handle_text(text, sender_id=sender)
        state = await self.agent.tracker_store.retrieve(sender)
        print(f"DIALOGUE {text}: {responses}", flush=True)
        return state, responses

    def test_full_malay_order_with_checkout_addition(self):
        async def scenario():
            sender = "scenario2-full-malay"
            state, messages = await self.say(sender, "Assalamualaikum, boleh tengok menu?")
            self.assertTrue(any("FOOD MENU" in m.get("text", "") for m in messages))
            state, _ = await self.say(sender, "nak nasi lemak ayam")
            self.assertEqual(state.get_slot("requested_slot"), "current_quantity")
            state, _ = await self.say(sender, "satu je")
            self.assertEqual(state.get_slot("requested_slot"), "current_customization")
            state, _ = await self.say(sender, "Biasa sahaja")
            self.assertEqual(state.get_slot("cart")[0]["customization"], "normal")
            self.assertTrue(state.get_slot("awaiting_more_items"))
            self.assertFalse(state.get_slot("awaiting_confirmation"))
            state, _ = await self.say(sender, "Itu sahaja pesanan saya")
            self.assertEqual(state.active_loop_name, "checkout_form")
            state, _ = await self.say(sender, "Saya nak penghantaran ke rumah")
            self.assertEqual(state.get_slot("requested_slot"), "location")
            state, _ = await self.say(sender, "saya nak tambah satu roti canai")
            self.assertEqual(state.active_loop_name, "item_order_form")
            self.assertEqual(state.get_slot("current_quantity"), 1)
            self.assertEqual(len(state.get_slot("cart")), 1)
            self.assertEqual(state.get_slot("order_type"), "delivery")
            self.assertIsNone(state.get_slot("location"))
            state, _ = await self.say(sender, "macam biasa")
            self.assertEqual(len(state.get_slot("cart")), 2)
            self.assertEqual(state.active_loop_name, "checkout_form")
            self.assertEqual(state.get_slot("requested_slot"), "location")
            address = "No. 21, Jalan Anggerik 3/2, Taman Harmoni, 40150 Shah Alam, Selangor"
            state, _ = await self.say(sender, "Alamat saya ialah " + address)
            self.assertEqual(state.get_slot("location"), address)
            self.assertEqual(state.get_slot("total_price"), 12.5)
            self.assertTrue(state.get_slot("awaiting_confirmation"))
            state, messages = await self.say(sender, "Ya, saya nak sahkan pesanan")
            self.assertEqual(state.get_slot("cart"), [])
            self.assertTrue(any("confirmed successfully" in m.get("text", "") for m in messages))
        async def transport(remote, output, nlg, core, domain):
            return await self.local_action(remote, output, nlg, core, domain)
        with patch("rasa.core.actions.action.RemoteAction.run", new=transport):
            self.loop.run_until_complete(scenario())

    def test_checkout_cannot_drop_unfinished_item(self):
        async def scenario():
            sender = "scenario2-unfinished"
            await self.say(sender, "order roti canai")
            state, _ = await self.say(sender, "Itu sahaja pesanan saya")
            self.assertEqual(state.active_loop_name, "item_order_form")
            self.assertEqual(state.get_slot("requested_slot"), "current_quantity")
            self.assertEqual(state.get_slot("current_item"), "roti canai")
            state, _ = await self.say(sender, "one only")
            state, _ = await self.say(sender, "Itu sahaja pesanan saya")
            self.assertEqual(state.get_slot("requested_slot"), "current_customization")
            self.assertEqual(state.get_slot("cart"), [])
            state, _ = await self.say(sender, "normal sahaja")
            self.assertEqual(state.get_slot("cart")[0]["item"], "roti canai")
        async def transport(remote, output, nlg, core, domain):
            return await self.local_action(remote, output, nlg, core, domain)
        with patch("rasa.core.actions.action.RemoteAction.run", new=transport):
            self.loop.run_until_complete(scenario())

    def test_manglish_price_early_preference_queue_and_legitimate_repeats(self):
        async def price_without_order_change(sender):
            before = await self.agent.tracker_store.retrieve(sender)
            names = ("cart", "pending_items", "current_item", "current_quantity",
                     "current_customization", "requested_slot", "order_type", "location")
            expected = {name: copy.deepcopy(before.get_slot(name)) for name in names} if before else None
            state, messages = await self.say(sender, "Nasi lemak ayam berapa ya?")
            self.assertTrue(any("RM8.00" in m.get("text", "") for m in messages))
            if expected:
                self.assertEqual({name: state.get_slot(name) for name in names}, expected)
            else:
                self.assertEqual(state.get_slot("cart"), [])
                self.assertIsNone(state.get_slot("current_item"))
            return state

        async def scenario():
            sender = "scenario3-manglish"
            await price_without_order_change(sender)
            await self.say(sender, "I want nasi lemak ayam")
            state, _ = await self.say(sender, "Sambal extra pedas ya")
            self.assertEqual(state.get_slot("current_customization"), "extra spicy")
            self.assertEqual(state.get_slot("requested_slot"), "current_quantity")
            self.assertIsNone(state.get_slot("current_quantity"))
            self.assertEqual(state.get_slot("cart"), [])
            await price_without_order_change(sender)
            state, _ = await self.say(sender, "Tambah roti canai dua")
            self.assertEqual(state.get_slot("pending_items")[0]["quantity"], 2)
            self.assertEqual(state.get_slot("current_customization"), "extra spicy")
            self.assertIsNone(state.get_slot("current_quantity"))
            state, _ = await self.say(sender, "satu je")
            self.assertEqual(state.get_slot("cart")[0]["customization"], "extra spicy")
            self.assertEqual(state.get_slot("current_item"), "roti canai")
            self.assertEqual(state.get_slot("current_quantity"), 2)
            self.assertEqual(state.get_slot("requested_slot"), "current_customization")
            state, _ = await self.say(sender, "biasa je boss")
            self.assertEqual(len(state.get_slot("cart")), 2)
            await price_without_order_change(sender)
            for preference in ["Sambal extra pedas ya", "tak nak pedas langsung"]:
                await self.say(sender, "add nasi lemak ayam satu")
                state, _ = await self.say(sender, preference)
            nasi = [item for item in state.get_slot("cart") if item["item"] == "nasi lemak ayam"]
            self.assertEqual([(item["quantity"], item["customization"]) for item in nasi],
                             [(2, "extra spicy"), (1, "no spicy")])
            state, _ = await self.say(sender, "Itu sahaja pesanan saya")
            self.assertEqual(state.active_loop_name, "checkout_form")
            await price_without_order_change(sender)
            state, _ = await self.say(sender, "self pickup")
            self.assertEqual(state.get_slot("total_price"), 27.0)
            self.assertTrue(state.get_slot("awaiting_confirmation"))
        async def transport(remote, output, nlg, core, domain):
            return await self.local_action(remote, output, nlg, core, domain)
        with patch("rasa.core.actions.action.RemoteAction.run", new=transport):
            self.loop.run_until_complete(scenario())


if __name__ == "__main__":
    unittest.main()
