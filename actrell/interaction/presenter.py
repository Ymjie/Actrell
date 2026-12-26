"""The public boundary. Render only detached facts, after the transaction exits."""

from copy import deepcopy
from shlex import quote

from . import context, discovery, feedback, forms
from .content import Guidance
from .schema import object_schema


class Presenter:
    def __init__(self):
        self.guide = None
        try:
            self.guide = Guidance()
        except (ValueError, OSError) as error:
            self.diagnostic = str(error)

    def render(self, operation, result, *, ref=None):
        if self.guide is None:
            return {**result, "interaction_error": self.diagnostic}
        try:
            view = self._view(operation, deepcopy(result), ref)
            if operation == "architectures" and ref == "extraction":
                return view
            if view.get("reused"):
                view["replay_notice"] = self.guide.text("receipt.replay")
            return {**view, "interaction_version": self.guide.version}
        except Exception as error:
            return {**result, "interaction_error": f"{type(error).__name__}: {error}"}

    def _view(self, operation, data, ref):
        if operation == "architectures":
            return discovery.architecture(self.guide, data, ref)
        if operation == "compile" and "extraction" in data:
            return discovery.architecture(self.guide, data, ref, compiling=True)
        if operation in ("compile", "definitions") and data.get("definition"):
            fields = data["definition"]["inputs"]
            data["template"] = forms.template(fields)
            data["input_schema"] = object_schema(fields)
            if not data.get("check"):
                data["trial"] = self.guide.text("definition.trial", name=quote(data["qualified_name"]),
                                                key=data["definition_id"])
        if operation == "compile" and not data["check"]:
            data.pop("definition")
            data["guidance"] = self.guide.text("compile.saved")
        if operation == "definitions":
            if "differences" in data:
                data["guidance"] = self.guide.text("definitions.diff")
            elif "candidates" in data:
                data["guidance"] = self.guide.text("definitions.guide")
        if operation == "context" and ref:
            detail = data["detail"]
            if ref.startswith("contracts/"):
                data["detail"] = forms.operation(self.guide, detail)
            elif "total" in data:
                for row in detail.values():
                    context.record_view(self.guide, data["partition"], row)
            else:
                context.record_view(self.guide, data.get("partition", ref), detail)
        elif operation == "activate":
            context.record_view(self.guide, "gaps", data["gaps"])
        elif operation in ("context", "advance"):
            return context.summary(self.guide, data, advancing=operation == "advance")
        elif operation == "claim":
            for work in data["works"]:
                context.work_view(self.guide, work)
                context.compact_work(work)
            context.materials(data)
            if data["works"]:
                data["guidance"] = self.guide.text("receipt.claim")
        elif operation in ("propose", "submit"):
            work = data.get("pending", data)
            if "work_id" in work:
                if work["status"] == "queued":
                    for key in ("submission", "assignment", "bindings", "requirements", "acceptance"):
                        work.pop(key, None)
                    work["objective"] = context.annotated(self.guide, work["objective"])
                    data["next"] = "advance"
                    data["guidance"] = self.guide.text("receipt.queued")
                else:
                    context.work_view(self.guide, work)
                    if operation == "submit":
                        data["next"] = {"blocked": "resume", "ready": "claim", "running": "submit",
                                        "cancelled": "advance"}[work["status"]]
                context.compact_work(work)
            if "business" in data:
                row = data["business"]
                name = row["name"]
                data["business"] = {name: row}
                context.business_view(data)
                data["business"] = {"name": name, **data["business"].get(name, {"version": row["version"]})}
            if "history_ref" in data and data.get("role", {}).get("status") == "active" and not data.get("check"):
                data["guidance"] = self.guide.text("receipt.role")
            if data.get("outcome") == "rejected":
                data["guidance"] = self.guide.text("receipt.rejected")
            if "result" in data:
                context.submission(data)
            if "result" in data or "delivery" in data:
                data["next"] = "advance"
            if "proposal_options" in data:
                context.show_forms(self.guide, data, data.pop("proposal_options"), ["delivery"])
                if data.get("forms"):
                    data["next"] = "propose"
                    data["guidance"] = self.guide.text("receipt.offer")
        elif operation == "memory" and data.get("accepted"):
            data.pop("content", None)
        return data

    def failure(self, error, operation, *, instance=None, name=None):
        field = getattr(error, "field", None) or ""
        message = getattr(error, "message", str(error))
        violation = getattr(error, "violation", {"field": field, "code": "request.invalid", "parameters": {}})
        raw = {"accepted": False, "error": type(error).__name__, "field": field, "message": message,
               "category": getattr(error, "category", "parameters"), "code": violation["code"],
               "violation": violation}
        if self.guide is None:
            return {**raw, "interaction_error": self.diagnostic}
        try:
            return feedback.rejection(self.guide, deepcopy(raw), operation, instance, name)
        except Exception as problem:
            return {**raw, "interaction_error": f"{type(problem).__name__}: {problem}"}
