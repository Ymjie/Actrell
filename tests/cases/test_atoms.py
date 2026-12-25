import json
import unittest
from copy import deepcopy
from inspect import signature

from actrell.atoms import collection, revisions, transitions
from actrell.composition import atoms


class AtomTests(unittest.TestCase):
    def test_supplier_quotes_are_replaceable_until_sealed(self):
        bids = collection.new(["first", "second"], replace=True)
        quote = {"price": 150}
        collection.put(bids, "first", quote)
        quote["price"] = 200
        self.assertEqual(collection.entries(bids)["first"]["price"], 150)
        self.assertEqual(collection.put(bids, "first", {"price": 130}), 1)
        self.assertEqual(collection.missing(bids), ["second"])
        with self.assertRaises(ValueError):
            collection.seal(bids)
        with self.assertRaises(ValueError):
            collection.put(bids, "third", quote)
        collection.put(bids, "second", {"price": 135})
        self.assertNotIn("price", json.dumps(collection.progress(bids)))
        published = collection.seal(bids)
        self.assertEqual(published["first"]["price"], 130)
        published.clear()
        self.assertEqual(len(collection.entries(bids)), 2)
        with self.assertRaises(ValueError):
            collection.put(bids, "second", quote)
        with self.assertRaises(ValueError):
            collection.seal(bids)

    def test_open_collection_and_additional_rule(self):
        data = collection.new(minimum=2)
        other = collection.new(minimum=2)
        collection.put(data, "one", 3)
        with self.assertRaises(ValueError):
            collection.put(data, "one", 4)
        self.assertFalse(collection.ready(data))
        collection.put(data, "two", 4)
        self.assertTrue(collection.ready(data))

        def enough(entries):
            return sum(entries.values()) >= 10

        self.assertFalse(collection.ready(data, enough))
        with self.assertRaises(ValueError):
            collection.seal(data, enough)
        collection.put(data, "three", 5)
        self.assertTrue(collection.seal(data, enough))
        self.assertEqual(collection.entries(other), {})
        for options in ({"members": ["x", "x"]}, {"minimum": True}, {"members": ["x"], "minimum": 2}):
            with self.assertRaises(ValueError):
                collection.new(**options)

    def test_design_change_invalidates_dependent_drafts(self):
        book = revisions.new()
        payload = [1, None, {"enabled": False}]
        spec = revisions.add(book, "spec", payload, metadata={"owner": "A"})
        payload.clear()
        spec["metadata"].clear()
        design = revisions.add(book, "design", "draft", sources=[spec["id"]])
        image = revisions.add(book, "image", "render", sources=[design["id"]])
        book = json.loads(json.dumps(book))
        before = deepcopy(book)
        with self.assertRaises(ValueError):
            revisions.add(book, "spec", "cycle", sources=[image["id"]])
        self.assertEqual(before, book)
        new = revisions.add(book, "spec", "changed")
        self.assertEqual(new["number"], 2)
        self.assertTrue(revisions.valid(book, new["id"]))
        self.assertFalse(revisions.valid(book, image["id"]))
        self.assertEqual(revisions.current(book, "design"), design)
        self.assertEqual(revisions.get(book, spec["id"])["metadata"], {"owner": "A"})
        self.assertEqual(len(revisions.history(book, "spec")[0]["value"]), 3)
        with self.assertRaises(ValueError):
            revisions.add(book, "cover", "x", sources=[design["id"]])
        with self.assertRaises(ValueError):
            revisions.add(book, "cover", "x", sources=["missing"])
        self.assertIsNone(revisions.current(book, "cover"))

    def test_equipment_transitions_recheck_guards(self):
        rules = {"idle": {"start": "busy"}, "busy": {"return": ("idle", lambda unit: unit["safe"])}}
        one = {**transitions.new("idle"), "safe": True}
        two = transitions.new("idle")
        transitions.apply(one, rules, "start")
        self.assertEqual(transitions.allowed(one, rules), ["return"])
        one["safe"] = False
        self.assertFalse(transitions.can(one, rules, "return"))
        with self.assertRaises(ValueError):
            transitions.apply(one, rules, "return")
        self.assertEqual(one["status"], "busy")
        self.assertEqual(transitions.allowed(two, rules), ["start"])
        one["safe"] = True
        self.assertEqual(transitions.apply(one, rules, "return"), "idle")

    def test_discovery_examples_and_signatures(self):
        for module in (collection, revisions, transitions):
            detail = atoms(module.name)
            self.assertEqual(detail["methods"]["new"]["signature"], str(signature(module.new)))
            for example in detail["examples"]:
                with self.subTest(module=module.name, example=example):
                    exec(example, {module.name: module})
