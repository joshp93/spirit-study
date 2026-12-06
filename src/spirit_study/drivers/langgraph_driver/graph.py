"""Compile the typed LangGraph study graph."""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from spirit_study.contracts.driver import DriverContext
from spirit_study.contracts.run import Pack
from spirit_study.drivers.langgraph_driver import nodes
from spirit_study.drivers.langgraph_driver.state import StudyState
from spirit_study.pipeline.stages import StageOps

MODELLED_STATE_TYPES = (
    ("spirit_study.contracts.finding", "Finding"),
    ("spirit_study.contracts.finding", "EvidenceRef"),
    ("spirit_study.contracts.definition", "Definition"),
    ("spirit_study.contracts.verification", "Verification"),
    ("spirit_study.contracts.verification", "ClaimCheck"),
    ("spirit_study.contracts.verification", "CitationCheck"),
)


def build_checkpointer() -> InMemorySaver:
    """Return an in-memory checkpointer that records project contracts."""
    serde = JsonPlusSerializer(allowed_msgpack_modules=list(MODELLED_STATE_TYPES))
    return InMemorySaver(serde=serde)


def build_study_graph(
    ops: StageOps,
    ctx: DriverContext,
    max_rounds: int,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """Compile the analysis-synthesis-verification graph.

    Args:
        ops: Shared stage operations.
        ctx: The driver context for the run.
        max_rounds: The maximum number of verification rounds.
        checkpointer: Checkpointer used to persist and resume a thread.

    Returns:
        A compiled graph ready for invocation.
    """
    packs: list[Pack] = sorted(ctx.packs, key=lambda pack: pack.pack_id)
    packs_by_id: Mapping[str, Pack] = {pack.pack_id: pack for pack in packs}
    builder = StateGraph(StudyState)
    builder.add_node("fan_out", partial(nodes.fan_out_node, packs=packs))
    builder.add_node(
        "analyse_pack",
        partial(nodes.analyse_pack, ops=ops, packs=packs_by_id),
    )
    builder.add_node(
        "synthesis",
        partial(nodes.synthesise_first, ops=ops, ctx=ctx),
    )
    builder.add_node("verify", partial(nodes.verify, ops=ops))
    builder.add_node("revise", partial(nodes.revise, ops=ops))
    builder.add_node("finalize", partial(nodes.finalize, ops=ops))
    builder.add_edge(START, "fan_out")
    builder.add_edge("analyse_pack", "synthesis")
    builder.add_edge("synthesis", "verify")
    builder.add_conditional_edges(
        "verify",
        partial(nodes.route_after_verification, max_rounds=max_rounds),
        ["revise", "finalize"],
    )
    builder.add_edge("revise", "verify")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)
