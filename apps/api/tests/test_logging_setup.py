import logging
import sys

from study_tutor.logging_setup import RedactExceptionFilter, configure_logging


def test_filter_drops_traceback_and_exception_text() -> None:
    try:
        raise RuntimeError("learner answer: secret")
    except RuntimeError:
        record = logging.LogRecord(
            "uvicorn.error", logging.ERROR, __file__, 1, "Exception in ASGI application", None, sys.exc_info()
        )

    assert RedactExceptionFilter().filter(record) is True
    output = logging.Formatter("%(message)s").format(record)

    assert "RuntimeError" in output
    assert "secret" not in output
    assert "Traceback" not in output


def test_configure_logging_attaches_the_filter_once() -> None:
    uvicorn_errors = logging.getLogger("uvicorn.error")
    before = [f for f in uvicorn_errors.filters if isinstance(f, RedactExceptionFilter)]
    for existing in before:
        uvicorn_errors.removeFilter(existing)
    try:
        configure_logging()
        configure_logging()
        assert len([f for f in uvicorn_errors.filters if isinstance(f, RedactExceptionFilter)]) == 1
    finally:
        for added in [f for f in uvicorn_errors.filters if isinstance(f, RedactExceptionFilter)]:
            uvicorn_errors.removeFilter(added)
        for existing in before:
            uvicorn_errors.addFilter(existing)
