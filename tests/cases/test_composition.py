import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from actrell import DeclarationError, ExecutionOptions, InvalidRequest, InvalidState, Runtime, action
from actrell.architectures.builtins import independent_analysis, quorum_vote, task_submission_review
from actrell.atoms import revisions
from actrell.composition import Composition, Part

from . import counter


def definition(name, parts, initial_state, *extra):
    return SimpleNamespace(name=name, version="1", description="test", initial_state=initial_state,
                           composition=parts, actions=extra)


class CompositionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.runtime = Runtime(tmp.name, config={"architectures": {"builtins": []}})

    def test_mix_a_complete_architecture_with_local_revisions(self):
        def resolved(state):
            row = revisions.current(state["log"], "question")
            return row is None or row["value"] == "resolved"

        @action(available=lambda state: quorum_vote.voting(state["poll"]))
        def update(state, status: str):
            return revisions.add(state["log"], "question", status)

        parts = Composition(poll=Part(quorum_vote, "1.0", guards={"close": resolved},
                                      instructions="达到人数且没有待核实问题才能封票。"))
        self.runtime.register(definition("decision", parts, lambda: {
            "poll": {"choices": ["A", "B"]}, "log": revisions.new(),
        }, update))
        item = self.runtime.activate("decision")
        item.execute("poll.cast", item.describe("poll.cast")["examples"][0])
        self.assertIn("poll.close", item.describe()["actions"])
        item.execute("update", {"status": "open"})
        self.assertNotIn("poll.close", item.context()["context"]["available_actions"])
        with self.assertRaises(InvalidState):
            item.execute("poll.close")
        item.execute("update", {"status": "resolved"})
        item.execute("poll.close")
        self.assertEqual(set(item.describe()["actions"]), {"poll.tally"})
        with self.assertRaises(InvalidState):
            item.execute("update", {"status": "open"})

    def test_independent_names_and_dynamic_examples(self):
        parts = Composition(work=Part(task_submission_review, "1.0"), analysis=Part(independent_analysis, "1.0"))
        model = definition("pair", parts, lambda: {"work": {"outcome": "check"}, "analysis": {"question": "why"}})
        self.runtime.register(model)
        pair = self.runtime.activate("pair")
        pair.execute("work.create_task", {"title": "check"})
        self.assertIn("task_id", pair.describe("work.publish")["params"])
        for name in ("A", "B"):
            sample = pair.describe("analysis.submit")["examples"][0]
            self.assertEqual(sample["participant"], name)
            pair.execute("analysis.submit", sample)
        self.assertIn("round", pair.describe("analysis.publish")["params"])
        self.assertIn("work.publish", pair.context()["context"]["available_actions"])
        self.assertNotIn("workspace", pair.context()["context"]["parts"]["analysis"])
        pair.execute("analysis.publish", {"round": 1})
        self.assertFalse(pair.state["work"]["artifacts"]["records"])

    def test_nested_derivation_guards_defaults_and_reopen(self):
        def unique(state):
            return sum(n > 0 for n in quorum_vote.tally(state["poll"])["counts"].values()) == 1

        ballot = Part(quorum_vote, "1.0", guards={"close": unique}, instructions="一致后封票")
        single = definition("unanimous", Composition(poll=ballot), lambda choices: {"poll": {"choices": choices}})
        parts = Composition(first=Part(single, "1"), second=Part(single, "1"))
        both = definition("both", parts, lambda: {"first": {"choices": ["A", "B"]}, "second": {"choices": ["C", "D"]}})
        self.runtime.register(both)
        details = self.runtime.describe("both", development=True)
        inner = details["parts"]["first"]["parts"]["poll"]
        self.assertEqual(inner["guarded_actions"], ["close"])
        self.assertEqual(inner["atoms"][0]["name"], "collection")
        item = self.runtime.activate("both")
        self.assertNotIn("first.poll.close", item.describe()["actions"])
        for member, choice in (("a", "A"), ("b", "B")):
            item.execute("first.poll.cast", {"voter": member, "choice": choice})
        with self.assertRaises(InvalidState):
            item.execute("first.poll.close")
        self.assertEqual(item.describe("second.poll.cast")["examples"][0]["choice"], "C")
        item.execute("first.poll.cast", {"voter": "b", "choice": "A"})
        item.execute("first.poll.close")
        rt = Runtime(self.root)
        rt.register(both)
        self.assertTrue(quorum_vote.context(rt.open(item.id).state["first"]["poll"])["closed"])
        self.assertFalse(quorum_vote.context(item.state["second"]["poll"])["closed"])

    def test_alias_atomic_call_rollback_and_replay(self):
        parts = Composition(left=Part(counter, "1.0", exports={"increment": "add"}),
                            right=Part(counter, "1.0", writable=lambda s: s["left"]["value"] < 2))

        @action
        def both(state, amount: int = 1):
            parts.call(state, "add", amount=amount)
            return parts.call(state, "right.increment", amount=amount)

        self.runtime.register(definition("double", parts, lambda: {}, both))
        item = self.runtime.activate("double")
        self.assertNotIn("left.read", item.describe()["actions"])
        with self.assertRaises(InvalidState):
            item.execute("both", {"amount": 2})
        self.assertEqual(item.state["left"]["value"], 0)
        self.assertTrue(item.execute("both", options=ExecutionOptions(check=True))["changed"])
        opt = ExecutionOptions(request_id="one")
        self.assertEqual(item.execute("both", options=opt)["revision"], 2)
        self.assertTrue(item.execute("both", options=opt)["reused"])
        self.assertEqual(item.execute("right.read")["result"], 1)

    def test_invalid_definitions_and_child_validation(self):
        part = Part(counter, "1.0", exports={"read": "total"})
        with self.assertRaisesRegex(DeclarationError, "atom"):
            self.runtime.register(definition("raw", Composition(raw=Part(revisions, "1.0")), lambda: {}))
        cycle = definition("cycle", None, lambda: {})
        cycle.composition = Composition(nested=Part(cycle, "1"))
        with self.assertRaisesRegex(DeclarationError, "cyclic"):
            self.runtime.register(cycle)
        for parts in (Composition(a=part, b=part), Composition(a=Part(counter, "2")),
                      Composition(a=Part(counter, "1.0", guards={"bad": bool}))):
            with self.assertRaises(DeclarationError):
                self.runtime.register(definition("bad", parts, lambda: {}))
        self.runtime.register(definition("missing", Composition(a=Part(quorum_vote, "1.0")), lambda: {}))
        with self.assertRaises(InvalidRequest):
            self.runtime.activate("missing")
        self.runtime.register(definition("bad", Composition(a=Part(quorum_vote, "1.0")),
                                         lambda: {"a": {"choices": ["same", "same"]}}))
        with self.assertRaises(ValueError):
            self.runtime.activate("bad")
        self.assertEqual(self.runtime.instances(), [])
