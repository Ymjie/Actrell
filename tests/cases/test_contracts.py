import unittest

from actrell import InvalidRequest
from actrell.interaction import failure, forms, validate
from actrell.interaction.forms import form
from actrell.kernel.contracts import contract, parse


class ContractTests(unittest.TestCase):
    def test_optional_shape_on_start_action_and_repair(self):
        fields = contract({"group": {"required": False, "type": "object", "fields": {
            "name": {"type": "string"}, "count": {"required": False, "anyOf": [
                {"type": "integer"}, {"type": "null"}]}}}})
        expected = {"group": {"name": "string", "count?": {"anyOf": ["integer", "null"]}}}
        self.assertEqual(form(fields, key="inputs")["shapes"], expected)
        self.assertEqual(forms({"write": fields})["shapes"]["write"], expected)
        self.assertEqual(form(fields)["shapes"], expected)

    def test_nested_defaults_and_bounds(self):
        row = {"type": "object", "fields": {"year": {"type": "integer", "minimum": 1},
                                          "unit": {"enum": ["元"], "default": "元"}}}
        fields = contract({
            "rows": {"type": "array", "items": row, "minItems": 1},
            "basis": {"type": "string", "minLength": 1, "required": False}})
        self.assertEqual(parse(fields, {"rows": [{"year": 2020}]}), {"rows": [{"year": 2020, "unit": "元"}]})
        for path, args in [("rows", {"rows": []}), ("round", {"round": 1}),
                           ("rows[1].year", {"rows": [{"year": 1}, {"year": False}]}),
                           ("basis", {"rows": [{"year": 1}], "basis": ""})]:
            with self.assertRaises(InvalidRequest) as caught:
                parse(fields, args)
            self.assertEqual(caught.exception.field, path)

    def test_forms_and_nested_repair(self):
        rules = contract({"key": {"enum": [7]}, "status": {"enum": ["a", "b"]},
                          "extra": {"type": "string", "required": False},
                          "rows": {"type": "array", "items": {"type": "object", "fields": {
                              "n": {"type": "integer"}, "label": {"type": "string"}}}}})
        view = forms({"op": rules})
        self.assertEqual(view["actions"]["op"], {"key": 7})
        self.assertEqual(view["optional"]["op"], ["extra"])
        self.assertEqual(view["fill"]["op"]["status"], {"enum": ["a", "b"]})
        params = {"key": 7, "status": "b", "rows": [{"label": "a", "n": 2}, {"label": "b", "n": "3"}]}
        with self.assertRaises(InvalidRequest) as rejected:
            validate(rules, params)
        error = failure(rejected.exception)
        self.assertEqual(error["field"], "rows[1].n")
        self.assertEqual(error["fill"], {"rows": {"1": {"n": "integer"}}})
        self.assertEqual(error["value"], "3")
        error["template"]["rows"][1]["n"] = 3
        self.assertEqual(validate(rules, error["template"])["rows"][1], {"label": "b", "n": 3})
        self.assertEqual(forms({"big": contract({"label": {"description": "x" * 1400}})})["more"], ["action/big"])

    def test_contract_rejections(self):
        for spec in ({"type": "reference"}, {"type": "code"}, {"type": "number", "minimum": "1"},
                     {"required": 1}, {"enum": []}, {"type": "object", "fields": []}, {"execute": "x"}):
            with self.assertRaises(InvalidRequest):
                contract({"fixed": spec})

    def test_unique_after_defaults(self):
        fields = contract({"members": {"type": "array", "uniqueItems": True, "items": {
            "type": "object", "fields": {"name": {"type": "string", "default": "A"}}}}})
        with self.assertRaisesRegex(InvalidRequest, "distinct"):
            parse(fields, {"members": [{}, {"name": "A"}]})
