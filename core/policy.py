"""Project transaction records onto the public architecture interface."""

from types import MappingProxyType

from .architectures import Artifact, Assignment, Delivery, Evidence, Kernel, Reply


def reply_view(reply):
    return Reply(reply["verdict"], reply["summary"], tuple(reply["artifacts"]))


def assignment_view(item):
    return Assignment(
        id=item["assignment_id"],
        stage_id=item["stage"],
        parent=item["parent"],
        role=item["role"],
        identity=item["identity"],
        responsibility=item["responsibility"],
        question=item["question"],
        constraints=tuple(item["constraints"]),
        inputs=tuple(item["inputs"]),
        supersede=tuple(item["supersede"]),
        writable=bool(item["output_dir"]),
        status=item["status"],
        session_id=item.get("session_id"),
        thread_id=item.get("thread_id"),
        reply=reply_view(item["reply"]) if "reply" in item else None,
    )


def kernel_view(work_item) -> Kernel:
    data, stage = work_item.data, work_item.stage

    def current_evidence(criterion):
        # A newer invalid observation supersedes older ones for the same criterion.
        for item in reversed(data["evidence"]):
            if item["criterion"] == criterion:
                return item["revision"] if work_item.valid_evidence(item, work_item.accepted()) else None
        return None

    artifacts = {
        ref: Artifact(
            actor=item["actor"],
            original=item["original"],
            in_stage=work_item.artifacts.in_stage(item),
            sources=tuple(item["sources"]),
            digest=item["digest"],
            format=item["format"],
        )
        for ref, item in data["artifacts"].items()
    }
    assignments = {key: assignment_view(item) for key, item in data["assignments"].items()}
    deliveries = {
        key: Delivery(item["stage"], item["status"], tuple(item["files"]))
        for key, item in data["deliveries"].items()
    }
    return Kernel(
        work_id=data["work_id"],
        status=data["status"],
        outcome=data["outcome"],
        criteria=tuple(data["acceptance"]),
        expected=tuple(data["expected"]),
        constraints=tuple(data["constraints"]),
        next_revision=work_item.base_revision + 1,
        actor_id=work_item.actor["id"],
        identity=work_item.actor["identity"],
        stage_id=stage["id"],
        features=frozenset(stage["features"]),
        stage_requirements=frozenset(stage["stage_requirements"]),
        assignments=MappingProxyType(assignments),
        artifacts=MappingProxyType(artifacts),
        deliveries=MappingProxyType(deliveries),
        evidence=tuple(
            Evidence(item["criterion"], item["revision"], item["basis"], tuple(item["refs"]), item["receipt"])
            for item in data["evidence"]
        ),
        current=lambda refs: not work_item.artifacts.stale(refs),
        current_evidence=current_evidence,
    )
