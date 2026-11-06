from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from study_tutor.tutor import nodes
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.routing import (
    route_after_decide,
    route_after_evaluate,
    route_after_pick,
    route_after_record,
)
from study_tutor.tutor.state import TutorState

RECURSION_LIMIT = 200

TutorGraph = CompiledStateGraph[TutorState, TutorContext, TutorState, TutorState]


def thread_id(learner_id: str, session_id: str) -> str:
    return f"{learner_id}:{session_id}"


def build_tutor_graph() -> StateGraph[TutorState, TutorContext, TutorState, TutorState]:
    builder = StateGraph(TutorState, context_schema=TutorContext)
    builder.add_node("pick_topic", nodes.pick_topic)
    builder.add_node("retrieve", nodes.retrieve)
    builder.add_node("teach", nodes.teach)
    builder.add_node("make_quiz", nodes.make_quiz)
    builder.add_node("ask", nodes.ask)
    builder.add_node("evaluate", nodes.evaluate)
    builder.add_node("record_progress", nodes.record_progress)
    builder.add_node("decide", nodes.decide)
    builder.add_node("finish", nodes.finish)

    builder.add_edge(START, "pick_topic")
    builder.add_conditional_edges(
        "pick_topic", route_after_pick, {"retrieve": "retrieve", "finish": "finish"}
    )
    builder.add_edge("retrieve", "teach")
    builder.add_edge("teach", "make_quiz")
    builder.add_edge("make_quiz", "ask")
    builder.add_edge("ask", "evaluate")
    builder.add_conditional_edges(
        "evaluate", route_after_evaluate, {"ask": "ask", "record_progress": "record_progress"}
    )
    builder.add_conditional_edges(
        "record_progress", route_after_record, {"decide": "decide", "finish": "finish"}
    )
    builder.add_conditional_edges(
        "decide", route_after_decide, {"pick_topic": "pick_topic", "finish": "finish"}
    )
    builder.add_edge("finish", END)
    return builder


def compile_tutor_graph(checkpointer: BaseCheckpointSaver[str]) -> TutorGraph:
    return build_tutor_graph().compile(checkpointer=checkpointer)
