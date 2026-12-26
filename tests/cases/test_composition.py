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
                           composition=parts, actions=extra, advance=schedule)


def schedule(state, flow):
    choices = [name for name, spec in flow.model.actions.items() if not spec.metadata["read_only"]]
    forms = flow.forms(*choices)
    if forms:
        flow.offer("test", "选择操作", forms)


def take(item):
    item.advance()
    return item.claim()["works"][0]


def send(item, selected, params=None):
    return item.submit(take(item)["claim"], params, form=selected)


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

        parts = Composition(poll=Part(quorum_vote, quorum_vote.version, guards={"close": resolved},
                                      instructions="达到人数且没有待核实问题才能封票。"))
        self.runtime.register(definition("decision", parts, lambda: {
            "poll": {"choices": ["A", "B"]}, "log": revisions.new(),
        }, update))
        item = self.runtime.activate("decision")
        send(item, "poll.cast", {"voter": "v", "choice": "A"})
        work = take(item)
        self.assertIn("poll.close", work["forms"])
        item.submit(work["claim"], {"status": "open"}, form="update")
        work = take(item)
        self.assertNotIn("poll.close", work["forms"])
        with self.assertRaises(InvalidRequest):
            item.submit(work["claim"], form="poll.close")
        item.submit(work["claim"], {"status": "resolved"}, form="update")
        send(item, "poll.close")
        self.assertTrue(item.state["poll"]["ballots"]["sealed"])

    def test_component_summary(self):
        parts = Composition(work=Part(task_submission_review, task_submission_review.version),
                            analysis=Part(independent_analysis, independent_analysis.version))
        model = definition("pair", parts, lambda: {"work": {"outcome": "check"}, "analysis": {"question": "why"}})
        self.runtime.register(model)
        pair = self.runtime.activate("pair")
        send(pair, "work.create_task", {"title": "check"})
        for name in ["A", "B"]:
            send(pair, "analysis.submit", {"round": 1, "participant": name, "conclusion": "ok", "basis": "x"})
        send(pair, "analysis.publish", {"round": 1})
        self.assertNotIn("workspace", pair.context()["context"]["parts"]["analysis"])
        self.assertFalse(pair.state["work"]["artifacts"]["records"])

    def test_nested_derivation_guards_defaults_and_reopen(self):
        def unique(state):
            return sum(n > 0 for n in quorum_vote.tally(state["poll"])["counts"].values()) == 1

        ballot = Part(quorum_vote, quorum_vote.version, guards={"close": unique}, instructions="一致后封票")
        single = definition("unanimous", Composition(poll=ballot), lambda choices: {"poll": {"choices": choices}})
        parts = Composition(first=Part(single, "1"), second=Part(single, "1"))
        both = definition("both", parts, lambda: {"first": {"choices": ["A", "B"]}, "second": {"choices": ["C", "D"]}})
        self.runtime.register(both)
        details = self.runtime.describe("both", development=True)
        inner = details["parts"]["first"]["parts"]["poll"]
        self.assertEqual(inner["guarded_actions"], ["close"])
        self.assertEqual(inner["atoms"][0]["name"], "collection")
        item = self.runtime.activate("both")
        for member, choice in (("a", "A"), ("b", "B")):
            send(item, "first.poll.cast", {"voter": member, "choice": choice})
        work = take(item)
        self.assertNotIn("first.poll.close", work["forms"])
        item.submit(work["claim"], {"voter": "b", "choice": "A"}, form="first.poll.cast")
        send(item, "first.poll.close")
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
        work = take(item)
        self.assertNotIn("left.read", work["forms"])
        token = work["claim"]
        with self.assertRaises(InvalidState):
            item.submit(token, {"amount": 2}, form="both")
        self.assertEqual(item.state["left"]["value"], 0)
        self.assertTrue(item.submit(token, form="both", options=ExecutionOptions(check=True))["changed"])
        opt = ExecutionOptions(request_id="one")
        self.assertEqual(item.submit(token, form="both", options=opt)["revision"], 4)
        self.assertTrue(item.submit(token, form="both", options=opt)["reused"])
        self.assertEqual(item.state["right"]["value"], 1)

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
        self.runtime.register(definition("missing", Composition(a=Part(quorum_vote, quorum_vote.version)), lambda: {}))
        with self.assertRaises(InvalidRequest):
            self.runtime.activate("missing")
        self.runtime.register(definition("bad", Composition(a=Part(quorum_vote, quorum_vote.version)),
                                         lambda: {"a": {"choices": ["same", "same"]}}))
        with self.assertRaises(ValueError):
            self.runtime.activate("bad")
        self.assertEqual(self.runtime.instances(), [])
