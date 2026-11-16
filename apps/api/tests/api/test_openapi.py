import json
from pathlib import Path

from study_tutor.openapi import build_schema

COMMITTED = Path(__file__).parents[4] / "packages" / "api-types" / "openapi.json"
EVENTS = [
    "TopicStartedEvent",
    "LessonDeltaEvent",
    "QuestionEvent",
    "FeedbackEvent",
    "TopicCompleteEvent",
    "DecisionEvent",
    "SessionFinishedEvent",
    "ErrorEvent",
]


def test_operation_ids_are_stable() -> None:
    schema = build_schema()
    operations = {
        op["operationId"]
        for path in schema["paths"].values()
        for op in path.values()
        if isinstance(op, dict) and "operationId" in op
    }
    assert {
        "getHealth",
        "register",
        "login",
        "logout",
        "getMe",
        "createProfile",
        "getProfile",
        "getProgress",
        "resetProgress",
        "startSession",
        "getSession",
        "advanceSession",
        "deleteAccount",
    } <= operations


def test_event_discriminators_are_required() -> None:
    schemas = build_schema()["components"]["schemas"]
    for name in EVENTS:
        assert "event" in schemas[name]["required"], name
    assert "ErrorOut" in schemas


def test_committed_schema_is_up_to_date() -> None:
    assert json.loads(COMMITTED.read_text()) == build_schema(), "Run `pnpm api-types` and commit the result."
