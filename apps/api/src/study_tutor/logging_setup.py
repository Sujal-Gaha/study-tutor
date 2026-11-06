import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # aiosqlite logs every statement with its parameters at DEBUG, which would leak learner content.
    logging.getLogger("aiosqlite").setLevel(logging.INFO)
