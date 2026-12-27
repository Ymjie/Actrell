from actrell import InvalidRequest, Runtime

from . import IsolatedHome


class Review(IsolatedHome):
    def test_hidden_source_differences_and_all_activation_paths(self):
        directory = self.library / "team"
        directory.mkdir(parents=True)
        original = "多个方向可以并行"
        (directory / "ARCHITECTURE.md").write_text(original)
        runtime = Runtime(self.home / "work")
        version = runtime.architectures("team")["version"]
        definition = {"goal": "研究", "rules": ["只能串行"]}
        key = runtime.compile("team", definition=definition, version=version)["definition_id"]
        material = runtime.definitions("team", reconstruct=key)
        self.assertEqual(set(material), {"definition_id", "definition", "files"})
        self.assertNotIn(original, str(material))
        self.assertNotIn("basis", material["definition"])
        behavior = runtime.definitions("team", behavior=key)
        self.assertNotIn(original, str(behavior))
        self.assertNotIn(original, str(runtime.start(**behavior["trial_start"])))
        trial = runtime.start(**behavior["trial_start"], inputs={})
        self.assertEqual(trial["definition_id"], key)
        self.assertNotIn(original, str(runtime.read(trial["instance_id"], "definition")))
        with self.assertRaises(InvalidRequest):
            runtime.read(trial["instance_id"], "original")
        report = {"reconstruction": "只能串行", "trials": [trial["instance_id"]],
                  "checks": [{"source": original, "implementation": "rules", "scenario": "并行", "result": "受限"}],
                  "differences": ["过度约束"]}
        for _ in range(2):
            self.assertFalse(runtime.definitions("team", review=key, report=report)["approved"])
        self.assertEqual(len(runtime.definitions("team", ref=key)["reviews"]), 1)
        for invoke in (lambda: runtime.start("team", {}), lambda: runtime.start("team", {}, definition_id=key),
                       lambda: runtime.definitions("team", select=key),
                       lambda: runtime.definitions("team", export=key, output=directory)):
            with self.assertRaises(InvalidRequest) as rejected:
                invoke()
            self.assertEqual(rejected.exception.code, "definition.review_required")
        self.assertFalse(runtime.instances())
        fixed = dict(definition, rules=["支持同时开展不同调查"])
        new = runtime.compile("team", definition=fixed, version=version)["definition_id"]
        with self.assertRaises(InvalidRequest):
            runtime.definitions("team", review=new, report=report)
        report.update(reconstruction="允许并行", trials=[], differences=[], corrections=["恢复并行"])
        report["checks"][0]["result"] = "可并行"
        self.assertTrue(runtime.definitions("team", review=new, report=report)["approved"])
        runtime.definitions("team", select=new)
        live = runtime.start("team", {})
        runtime.definitions("team", review=new, report=dict(report, differences=["遗漏"]))
        with self.assertRaises(InvalidRequest):
            runtime.start("team", {})
        self.assertEqual(runtime.read(live["instance_id"])["rules"], fixed["rules"])

    def test_program_review_requires_business_trial_and_cost(self):
        directory = self.library / "notes"
        directory.mkdir(parents=True)
        (directory / "ARCHITECTURE.md").write_text("保存进展")
        (directory / "architecture.py").write_text(
            "def maintenance(ctx): return {'patch': {}}\ndef act(ctx): return {}\n")
        runtime = Runtime(self.home / "work")
        version = runtime.architectures("notes")["version"]
        runtime.trust("notes", version=version)
        key = runtime.compile("notes", version=version, definition={"goal": "保存进展"})["definition_id"]
        view = runtime.definitions("notes", behavior=key)
        trial = runtime.start(**view["trial_start"], inputs={})["instance_id"]
        report = {"reconstruction": "保存进展", "differences": [], "trials": [trial],
                  "checks": [{"source": "保存进展", "implementation": "record", "scenario": "保存", "result": "成功"}]}
        with self.assertRaises(InvalidRequest):
            runtime.definitions("notes", review=key, report=report)
        fields = view["usability"]
        report["usability"] = {**dict.fromkeys(fields, "已试跑"), "cost": {**dict.fromkeys(fields["cost"], 0), "calls": 2}}
        runtime.maintain(trial, "patch")
        with self.assertRaises(InvalidRequest):
            runtime.definitions("notes", review=key, report=report)
        clean = runtime.start(**view["trial_start"], inputs={})["instance_id"]
        runtime.act(runtime.read(clean)["view_id"], "record", {"name": "进展", "value": 1})
        report["trials"] = [clean]
        self.assertTrue(runtime.definitions("notes", review=key, report=report)["approved"])

    def test_trials_are_scoped_by_source_even_with_identical_definition(self):
        folder = self.library / "proof"
        folder.mkdir(parents=True)
        runtime = Runtime(self.home / "work")
        for text in ("目标一", "目标二"):
            (folder / "ARCHITECTURE.md").write_text(text)
            version = runtime.architectures("proof")["version"]
            key = runtime.compile("proof", definition={"goal": "目标"}, version=version)["definition_id"]
            if text == "目标一":
                trial = runtime.start("proof", {}, definition_id=key, trial=True)
        self.assertEqual(trial["definition_id"], key)
        self.assertFalse(runtime.definitions("proof", behavior=key)["trials"])
        report = {"reconstruction": "目标", "differences": [], "trials": [trial["instance_id"]],
                  "checks": [{"source": "目标", "implementation": "goal", "scenario": "试验", "result": "通过"}]}
        with self.assertRaisesRegex(InvalidRequest, "当前候选"):
            runtime.definitions("proof", review=key, report=report)
