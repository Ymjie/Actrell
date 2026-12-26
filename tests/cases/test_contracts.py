import unittest

from actrell import InvalidRequest
from actrell.kernel.contracts import contract, parse


class ContractTests(unittest.TestCase):
    def test_nested_defaults_references_and_binding(self):
        row = {"type": "object", "fields": {"year": {"type": "integer", "minimum": 1},
                                          "unit": {"enum": ["元"], "default": "元"}}}
        fields = contract({"round": {"type": "integer"}}, {
            "rows": {"type": "array", "items": row, "minItems": 1},
            "basis": {"type": "reference", "required": False}}, bind={"round": 1})
        self.assertEqual(parse(fields, {"rows": [{"year": 2020}]}), {"rows": [{"year": 2020, "unit": "元"}]})
        for path, args in [("rows", {"rows": []}), ("round", {"round": 1}),
                           ("rows[1].year", {"rows": [{"year": 1}, {"year": False}]}),
                           ("basis", {"rows": [{"year": 1}], "basis": "gone"})]:
            with self.assertRaises(InvalidRequest) as caught:
                parse(fields, args, resolve=lambda ref: False)
            self.assertEqual(caught.exception.field, path)

    def test_contract_rejections(self):
        for spec in ({"type": "string"}, {"type": "code"}, {"type": "number", "minimum": "1"},
                     {"required": 1}, {"enum": []}, {"type": "object", "fields": []}, {"execute": "x"}):
            with self.assertRaises(InvalidRequest):
                contract({"fixed": {"type": "integer"}} if spec.get("type") == "string" else {}, {"fixed": spec})

    def test_unique_after_defaults(self):
        fields = contract({"members": {"type": "array", "uniqueItems": True, "items": {
            "type": "object", "fields": {"name": {"type": "string", "default": "A"}}}}})
        with self.assertRaisesRegex(InvalidRequest, "distinct"):
            parse(fields, {"members": [{}, {"name": "A"}]})
