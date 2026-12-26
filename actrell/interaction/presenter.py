"""The public boundary. Render only detached facts, after the transaction exits."""

from copy import deepcopy

from . import context, discovery, forms
from .content import Guidance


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
            return {**view, "interaction_version": self.guide.version}
        except Exception as error:
            return {**result, "interaction_error": f"{type(error).__name__}: {error}"}

    def _view(self, operation, data, ref):
        if operation == "architectures":
            return discovery.architecture(self.guide, data, ref)
        if operation == "context" and ref:
            detail = data["detail"]
            if ref.startswith("contracts/"):
                data["detail"] = forms.operation(self.guide, detail)
            elif ref == "works":
                for work in detail.values():
                    work["template"] = forms.template(work["submission"])
            elif ref.startswith("works/") or ref.startswith("W"):
                detail["template"] = forms.template(detail["submission"])
        elif operation in ("context", "advance", "activate"):
            return context.summary(data)
        elif operation == "claim":
            for work in data["works"]:
                work["template"] = forms.template(work["submission"])
        elif operation in ("propose", "submit"):
            work = data.get("pending", data)
            if "work_id" in work:
                work["template"] = forms.template(work["submission"])
        return data
