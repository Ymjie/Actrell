import unittest

from actrell import InvalidRequest
from actrell.kernel.constraints import Constraints
from actrell.kernel.definition import extract
from actrell.kernel.work import Flow, initialize
from .test_catalog import BASIC


class DynamicWork(unittest.TestCase):
    def setUp(self):
        definition = extract("交付", {**BASIC, "dynamic_roles": True, "parallel": 1})
        self.doc = {"definition": definition, "inputs": {}, "state": {"current": {}, "final": None},
                    "roles": {}, "works": {}, "results": {}, "events": []}
        hooks = Constraints()
        initialize(self.doc, hooks)
        self.flow = Flow(self.doc, hooks)

    def test_frozen_role_and_independent_review(self):
        flow = self.flow
        role = {"name": "会计", "duties": "核对", "kinds": ["budget"]}
        flow.propose({"role": role})
        flow.propose({"kind": "budget", "objective": "统计", "role": "会计", "review": True,
                      "submission": {"rows": {"type": "array", "items": {"type": "integer"}}}})
        flow.advance()
        work = flow.claim("甲")["works"][0]
        flow.propose({"role": {**role, "version": 1, "duties": "统计税额"}})
        flow.submit(work["claim"], {}, "release")
        again = flow.claim("乙")["works"][0]
        self.assertEqual(again["assignment"]["version"], 1)
        with self.assertRaises(InvalidRequest) as caught:
            flow.submit(again["claim"], {"rows": [True]})
        self.assertEqual(caught.exception.field, "rows[0]")
        flow.submit(again["claim"], {"rows": [1]})
        flow.advance()
        self.assertEqual(flow.claim("乙")["works"], [])
        review = flow.claim("丙")["works"][0]
        flow.submit(review["claim"], {"approved": True, "reason": "一致"})
        flow.propose({"kind": "finish", "materials": ["R1"], "objective": "交付",
                      "submission": {"source": {"type": "reference"}}})
        flow.advance()
        flow.submit(flow.claim("甲")["works"][0]["claim"], {"source": "R1"})
        self.assertEqual(flow.advance(), [])
        self.assertEqual(self.doc["sealed"]["result"], "R3")
