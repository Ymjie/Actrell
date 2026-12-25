"""共享事实查询与追加写入。"""

from ...kernel import Field, action
from .lib.factgraph import require_access, revise, search

TEAM = ("main", "member")


@action(group="事实", mode="read", roles=TEAM, guard=require_access, params={
    "id": Field(), "history": Field("flag", default=False), "tag": Field(repeat=True),
    "query": Field(), "type": Field(), "status": Field(), "source_agent": Field(), "limit": Field("int"),
})
def facts(work, call):
    """按标签、状态、来源或关键词检索事实。"""
    return work.response(result=search(work, call.action, call.params))


@action(group="事实", mode="read", roles=TEAM, guard=require_access)
def questions(work):
    """列出待核对的问题。"""
    return work.response(result=search(work, "questions", {}))


def append(work, verb, data):
    result = revise(work, verb, {"data": data})
    work.state["facts"].extend(result)
    return work.record(verb, result)


@action(group="事实", roles=TEAM, guard=require_access, fields={"data": Field("json", required=True)})
def add_fact(work, data):
    """新增一条或多条带标题的事实。"""
    return append(work, "add-fact", data)


@action(group="事实", roles=TEAM, guard=require_access, fields={"data": Field("json", required=True)})
def update_fact(work, data):
    """按 ID 追加修订，保留历史。"""
    return append(work, "update-fact", data)
