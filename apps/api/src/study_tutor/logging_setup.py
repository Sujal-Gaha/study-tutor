import logging


class RedactExceptionFilter(logging.Filter):
    """Drops exception text and tracebacks: messages can embed learner content (e.g. validation errors)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[0] is not None:
            record.msg = f"{record.getMessage()} ({record.exc_info[0].__name__})"
            record.args = None
            record.exc_info = None
            record.exc_text = None
        return True


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # aiosqlite logs every statement with its parameters at DEBUG, which would leak learner content.
    logging.getLogger("aiosqlite").setLevel(logging.INFO)
    # uvicorn logs the full traceback, including str(exc), for unhandled errors.
    uvicorn_errors = logging.getLogger("uvicorn.error")
    if not any(isinstance(f, RedactExceptionFilter) for f in uvicorn_errors.filters):
        uvicorn_errors.addFilter(RedactExceptionFilter())
