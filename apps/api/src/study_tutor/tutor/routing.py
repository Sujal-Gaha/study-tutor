from typing import Literal

from study_tutor.tutor.state import TutorState


def route_after_pick(state: TutorState) -> Literal["retrieve", "finish"]:
    return "retrieve" if state.get("topic") else "finish"


def route_after_evaluate(state: TutorState) -> Literal["ask", "record_progress"]:
    return "ask" if state.get("question_index", 0) < len(state.get("questions", [])) else "record_progress"


def route_after_record(state: TutorState) -> Literal["decide", "finish"]:
    return "decide" if state.get("next_topic") else "finish"


def route_after_decide(state: TutorState) -> Literal["pick_topic", "finish"]:
    return "finish" if state.get("finish_requested") else "pick_topic"
