"""Per-operation execution metrics. Logs ids and counts only, never content."""

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

logger = logging.getLogger("study_tutor.metrics")


@dataclass
class RunMetrics:
    operation: str
    ids: dict[str, str]
    llm_calls: int = 0
    llm_retries: int = 0
    llm_failures: int = 0
    # Callers that turn an exception into a response (e.g. an SSE error event) set this themselves.
    outcome: str = "ok"
    started: float = field(default_factory=time.perf_counter)


_current: ContextVar[RunMetrics | None] = ContextVar("run_metrics", default=None)


def record_llm_call(*, retries: int = 0, failed: bool = False) -> None:
    metrics = _current.get()
    if metrics is None:
        return
    metrics.llm_calls += 1
    metrics.llm_retries += retries
    if failed:
        metrics.llm_failures += 1


@asynccontextmanager
async def track(operation: str, **ids: str) -> AsyncIterator[RunMetrics]:
    metrics = RunMetrics(operation=operation, ids=ids)
    token = _current.set(metrics)
    try:
        yield metrics
    except (asyncio.CancelledError, GeneratorExit):
        # A dropped connection cancels the run or closes its stream; neither is a success.
        metrics.outcome = "cancelled"
        raise
    except Exception as exc:
        metrics.outcome = str(getattr(exc, "code", type(exc).__name__))
        raise
    finally:
        # Streaming responses can finish in a different context; the metrics are still logged.
        with contextlib.suppress(ValueError):
            _current.reset(token)
        logger.info(
            json.dumps(
                {
                    "operation": operation,
                    **ids,
                    "outcome": metrics.outcome,
                    "latency_ms": round((time.perf_counter() - metrics.started) * 1000, 1),
                    "llm_calls": metrics.llm_calls,
                    "llm_retries": metrics.llm_retries,
                    "llm_failures": metrics.llm_failures,
                }
            )
        )
