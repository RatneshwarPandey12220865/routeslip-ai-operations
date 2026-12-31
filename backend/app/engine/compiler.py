"""Turns a workflow definition into a LangGraph graph.

Every step becomes a node. After each node, routing moves to the next step whose `when` guard
holds, so a branch is a set of guarded steps. An approval step calls `interrupt`, which
checkpoints the run and frees the worker until somebody decides.
"""

from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select

from app import audit
from app.db import tenant_session
from app.engine.definition import ApprovalStep, Definition
from app.engine.executor import run_step
from app.engine.template import render
from app.models import Approval


class RunState(TypedDict, total=False):
    values: dict[str, Any]
    rejected: bool


def _merge(state: RunState, key: str, output: dict) -> dict:
    values = state["values"]
    return {**values, "steps": {**values["steps"], key: output}}


def _wait_for_person(tenant_id: str, run_id: str, step: ApprovalStep, values: dict) -> Approval:
    """Return the decided approval, or interrupt the graph until there is one.

    LangGraph runs the node again from the top on resume. The approval row is the only source of
    the decision, so a resume without one simply waits again.
    """
    while True:
        with tenant_session(tenant_id) as db:
            approval = db.scalar(
                select(Approval).where(Approval.run_id == run_id, Approval.step_key == step.key)
            )
            if approval is None:
                approval = Approval(
                    run_id=run_id,
                    step_key=step.key,
                    title=step.title,
                    reason=str(render(step.reason, values)),
                    facts=render(step.facts, values),
                    draft=render(step.draft, values),
                )
                db.add(approval)
                db.flush()
                audit.record(
                    db, tenant_id, "workflow engine", "approval.requested", f"run:{run_id}"
                )
                db.commit()
        if approval.status != "pending":
            return approval
        interrupt({"approval_id": approval.id})


def compile_graph(
    definition: Definition, tenant_id: str, run_id: str, checkpointer: BaseCheckpointSaver
):
    steps = definition.steps

    def node_for(step):
        def node(state: RunState) -> RunState:
            if not isinstance(step, ApprovalStep):
                output = run_step(tenant_id, run_id, step, state["values"])
                return {"values": _merge(state, step.key, output)}
            approval = _wait_for_person(tenant_id, run_id, step, state["values"])
            output = {"approved": approval.status == "approved", "note": approval.note}
            output["draft"] = approval.draft
            return {
                "values": _merge(state, step.key, output),
                "rejected": approval.status == "rejected",
            }

        return node

    def route_from(position: int):
        def route(state: RunState) -> str:
            if state.get("rejected"):
                return END
            for step in steps[position:]:
                if step.when is None or step.when.holds(state["values"]):
                    return step.key
            return END

        return route

    graph = StateGraph(RunState)
    for step in steps:
        graph.add_node(step.key, node_for(step))
    for position, source in enumerate([START, *(step.key for step in steps)]):
        targets = [step.key for step in steps[position:]]
        graph.add_conditional_edges(source, route_from(position), [*targets, END])
    return graph.compile(checkpointer=checkpointer)
