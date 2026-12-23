"""Opt-in implementation and review policies shared by the two team architectures."""

import argparse

from trellis.plugins import Driver


class TeamDriver(Driver):
    def describe_role(self, role, identity):
        if identity != "reviewer":
            return {}
        return {
            "read_only": True,
            "initial_inputs": "originals" if "original-first" in self.stage["features"] else "granted",
        }

    @property
    def stage(self):
        return self.goal["stages"][self.goal["current_stage"]]

    def authorize(self, action, actor, goal, details):
        if action == "delegate" and details.get("identity") == "reviewer" and details.get("output_dir"):
            raise ValueError("independent reviewer is read-only")
        if action == "bind" and details["assignment"]["identity"] == "reviewer":
            self.check_independence(details["assignment"], details["session_id"], details["thread_id"])

    def prior_assignments(self, assignment, session_id, thread_id):
        return {
            key
            for key, item in self.goal["assignments"].items()
            if key != assignment["assignment_id"]
            and (item.get("session_id") == session_id or thread_id and item.get("thread_id") == thread_id)
        }

    def check_independence(self, assignment, session_id, thread_id):
        prior = self.prior_assignments(assignment, session_id, thread_id)
        if prior and "original-first" in self.stage["features"]:
            raise ValueError("original-first needs a fresh session")
        pending = set(assignment["inputs"])
        visited = set()
        while prior and pending:
            ref = pending.pop()
            visited.add(ref)
            artifact = self.goal["artifacts"][ref]
            if artifact["actor"] in prior:
                raise ValueError(f"use an independent session to review {ref}")
            pending.update(set(artifact["sources"]) - visited)

    def prepare(self, request):
        if request["identity"] != "reviewer":
            return {}
        if "original-first" in self.stage["features"]:
            if any(not self.goal["artifacts"][key]["original"] for key in request["inputs"]):
                raise ValueError("original-first: supply only originals before the baseline")
            if not request["inputs"]:
                raise ValueError("original-first needs original inputs")
            return {"sharing": "independent", "sequence": ["baseline", "grant-input", "review"]}
        return {"sharing": "independent"}

    def commands(self):
        item = self.goal["assignments"].get(self.actor_id)
        staged = "original-first" in self.stage["features"]
        if item and item["identity"] == "reviewer":
            if staged:
                if self.actor_id not in self.state.get("baselines", {}):
                    return {"baseline": self.baseline}
                if not self.granted_refs():
                    return {}
            return {"review": self.review}
        commands = {}
        if staged:
            commands["grant-input"] = self.grant_input
        if not item and (
            staged or "independent-review" in self.stage["features"] or self.state.get("reviews")
            or self.state.get("criterion_reviews")
        ):
            commands["receipts"] = self.receipts
        return commands

    def receipts(self, arguments):
        parser = argparse.ArgumentParser(prog="coord receipts")
        parser.add_argument("--assignment")
        parser.add_argument("--brief", action="store_true", help="show review progress without the full evidence")
        args = parser.parse_args(arguments)
        key = args.assignment

        def view(item, current):
            if args.brief:
                fields = ("verdict", "revision", "evidence_revision")
                item = {name: item[name] for name in fields if name in item}
            return {**item, "current": current}

        result = {}
        for actor, request in self.goal["assignments"].items():
            if request["stage"] != self.stage["id"] or request["identity"] != "reviewer" or key and key != actor:
                continue
            reviews = self.state.get("reviews", {}).get(actor, {})
            baseline = self.state.get("baselines", {}).get(actor)
            if baseline and args.brief:
                baseline = {name: baseline[name] for name in ("refs", "revision")}
            result[actor] = {
                "session_id": request.get("session_id"),
                "verdict": request.get("reply", {}).get("verdict"),
                "baseline": baseline,
                "grants": [item for item in self.state.get("grants", []) if item["id"] == actor],
                "reviews": {
                    ref: view(item, self.current(item["dependencies"])) for ref, item in reviews.items()
                },
            }
            criteria = self.state.get("criterion_reviews", {}).get(actor, {})
            if criteria:
                result[actor]["criteria"] = {
                    name: view(item, self.criterion_review_current(name, item))
                    for name, item in criteria.items()
                }
        if key and not result:
            raise ValueError("unknown review assignment in this stage")
        return result

    def baseline(self, arguments):
        parser = argparse.ArgumentParser(prog="coord baseline")
        parser.add_argument("--basis", required=True)
        basis = parser.parse_args(arguments).basis.strip()
        if not basis:
            raise ValueError("describe the independent calculation")
        item = {
            "basis": basis,
            "refs": list(self.goal["assignments"][self.actor_id]["inputs"]),
            "revision": self.goal["revision"] + 1,
        }
        self.state.setdefault("baselines", {})[self.actor_id] = item
        return item

    def grant_input(self, arguments):
        parser = argparse.ArgumentParser(prog="coord grant-input")
        parser.add_argument("--assignment", required=True)
        parser.add_argument("--input", action="append", required=True)
        args = parser.parse_args(arguments)
        item = self.goal["assignments"].get(args.assignment)
        if (
            not item
            or item["status"] != "bound"
            or item["parent"] != self.actor_id
            or item["stage"] != self.stage["id"]
            or item["identity"] != "reviewer"
        ):
            raise ValueError("grant needs your bound reviewer")
        if args.assignment not in self.state.get("baselines", {}):
            raise ValueError("record baseline before granting files")
        refs = [ref for ref in dict.fromkeys(args.input) if ref not in item["inputs"]]
        if any(self.goal["artifacts"].get(ref, {}).get("original") for ref in refs):
            raise ValueError("baseline originals are fixed; use a fresh reviewer for a different set of originals")
        self.grant = (args.assignment, refs)
        if refs:
            self.state.setdefault("grants", []).append(
                {"id": args.assignment, "refs": refs, "revision": self.goal["revision"] + 1}
            )
        return {"assignment": args.assignment, "granted": refs}

    def additional_inputs(self, request):
        key, refs = getattr(self, "grant", (None, []))
        return refs if request["assignment_id"] == key else []

    def granted_refs(self):
        return {
            ref
            for grant in self.state.get("grants", [])
            if grant["id"] == self.actor_id
            for ref in grant["refs"]
        }

    def review(self, arguments):
        parser = argparse.ArgumentParser(prog="coord review")
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument("--ref", action="append")
        target.add_argument("--criterion")
        parser.add_argument("--evidence-revision", type=int)
        parser.add_argument("--verdict", choices=("pass", "fail", "uncertain"), required=True)
        parser.add_argument("--basis", required=True)
        args = parser.parse_args(arguments)
        request = self.goal["assignments"][self.actor_id]
        if not args.basis.strip():
            raise ValueError("supply a review basis")
        if args.criterion is not None:
            return self.review_criterion(request, args)
        if args.evidence_revision is not None or not set(args.ref) <= request["inputs"].keys():
            raise ValueError("supply only explicitly granted versions for a file review")
        if "original-first" in self.stage["features"] and not set(args.ref) <= self.granted_refs():
            raise ValueError("review only final references granted after the baseline")
        results = self.state.setdefault("reviews", {}).setdefault(self.actor_id, {})
        originals = [key for key in request["inputs"] if self.goal["artifacts"][key]["original"]]
        for ref in args.ref:
            results[ref] = {
                "verdict": args.verdict,
                "basis": args.basis,
                "dependencies": [*originals, ref],
                "digest": self.goal["artifacts"][ref]["digest"],
                "revision": self.goal["revision"] + 1,
            }
        return {"checked": args.ref, "verdict": args.verdict}

    def criterion_evidence(self, name):
        return next((item for item in reversed(self.goal["evidence"]) if item["criterion"] == name), None)

    def review_criterion(self, request, args):
        if "original-first" in self.stage["features"]:
            raise ValueError("original-first reviews a final version granted after the baseline")
        if self.prior_assignments(request, request["session_id"], request["thread_id"]):
            raise ValueError("a judgment review needs a fresh session")
        if args.criterion not in self.goal["acceptance"]:
            raise ValueError("unknown acceptance criterion")
        evidence = self.criterion_evidence(args.criterion)
        if not evidence or evidence["revision"] != args.evidence_revision or not self.current_evidence(evidence):
            raise ValueError("use the current --evidence-revision for this acceptance criterion")
        reviews = self.state.setdefault("criterion_reviews", {}).setdefault(self.actor_id, {})
        reviews[args.criterion] = {
            "verdict": args.verdict,
            "basis": args.basis,
            "dependencies": list(request["inputs"]),
            "evidence_revision": evidence["revision"],
            "revision": self.goal["revision"] + 1,
        }
        return {"criterion": args.criterion, "evidence_revision": evidence["revision"], "verdict": args.verdict}

    def criterion_review_current(self, name, item):
        evidence = self.criterion_evidence(name)
        return bool(
            evidence and evidence["revision"] == item["evidence_revision"]
            and self.current_evidence(evidence) and self.current(item["dependencies"])
        )

    def validate(self, request, reply):
        if request["identity"] == "reviewer" and reply["verdict"] == "accepted":
            required = {"independent-review", "original-first"}.intersection(self.stage["features"])
            key = request["assignment_id"]
            if required and not any(self.state.get(field, {}).get(key) for field in ("reviews", "criterion_reviews")):
                raise ValueError("missing explicit conclusions via coord review")

    def members(self, accepted):
        return {
            key
            for key in accepted
            if self.goal["assignments"][key]["identity"] == "member"
            and self.goal["assignments"][key]["stage"] == self.stage["id"]
        }

    def exit_gaps(self, goal, accepted, carry):
        gaps = []
        if "delegation" in self.stage["features"] and not self.members(accepted):
            gaps.append("delegation needs a current accepted implementation receipt")
        if {"independent-review", "original-first"}.intersection(self.stage.get("stage_requirements", [])):
            gaps.extend(self.review_gaps(goal, carry))
        return gaps

    def gaps(self, goal, accepted, deliver):
        gaps = self.exit_gaps(goal, accepted, deliver)
        if {"independent-review", "original-first"}.intersection(self.stage["features"]) - set(
            self.stage.get("stage_requirements", [])
        ):
            gaps.extend(self.review_gaps(goal, deliver))
        return gaps

    def accepted_reviews(self, goal, field):
        for key, results in self.state.get(field, {}).items():
            record = goal["assignments"][key]
            if (
                record["identity"] == "reviewer"
                and record["status"] == "returned"
                and record["reply"]["verdict"] == "accepted"
            ):
                for target, review in results.items():
                    yield key, target, review

    def review_gaps(self, goal, deliver):
        has_files = any(
            not item["original"] and (item["stage"] == self.stage["id"] or ref in self.stage["inherited"])
            for ref, item in goal["artifacts"].items()
        )
        if not deliver and not has_files and "original-first" not in self.stage["features"]:
            return self.criterion_gaps(goal)
        checked = set()
        failed = set()
        for key, ref, item in self.accepted_reviews(goal, "reviews"):
            source = goal["artifacts"][ref]
            if source["actor"] == key or item["digest"] != source["digest"] or not self.current(item["dependencies"]):
                continue
            (checked if item["verdict"] == "pass" else failed).add(ref)
        missing = set(deliver) - (checked - failed)
        if missing or not checked:
            return [f"independent-review needs current passing conclusions for {sorted(missing)}"]
        return []

    def criterion_gaps(self, goal):
        checked = set()
        failed = set()
        for _, name, item in self.accepted_reviews(goal, "criterion_reviews"):
            if self.criterion_review_current(name, item):
                (checked if item["verdict"] == "pass" else failed).add(name)
        missing = set(goal["acceptance"]) - (checked - failed)
        if missing:
            return [f"independent-review needs current passing conclusions for criteria {sorted(missing)}"]
        return []
