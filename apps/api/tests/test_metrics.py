import asyncio
import json
import logging
from unittest.mock import ANY

import pytest

from study_tutor.errors import LLMOutputError
from study_tutor.metrics import record_llm_call, track


async def test_track_logs_counts_and_ids(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")

    async with track("draft_syllabus", learner_id="L1"):
        record_llm_call(retries=2)
        record_llm_call(failed=True)

    payload = json.loads(caplog.records[-1].getMessage())
    assert payload == {
        "operation": "draft_syllabus",
        "learner_id": "L1",
        "outcome": "ok",
        "latency_ms": ANY,
        "llm_calls": 2,
        "llm_retries": 2,
        "llm_failures": 1,
    }


async def test_track_records_error_code(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")

    with pytest.raises(LLMOutputError):
        async with track("draft_quiz"):
            raise LLMOutputError("bad output")

    assert json.loads(caplog.records[-1].getMessage())["outcome"] == "llm_invalid_output"


async def test_track_logs_cancellation_as_cancelled(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")

    async def work() -> None:
        async with track("advance", session_id="S1"):
            await asyncio.sleep(10)

    task = asyncio.create_task(work())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert json.loads(caplog.records[-1].getMessage())["outcome"] == "cancelled"


def test_record_without_tracking_is_a_no_op(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")
    record_llm_call(retries=1)
    assert caplog.records == []
