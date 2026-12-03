"""Logging setup, called once when the app starts."""

import logging

_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"


def configure_logging(level: str = "INFO") -> None:
    """Send app logs (logging.getLogger(__name__)) to the console.

    Uvicorn configures its own loggers; this only adds a handler for the app's loggers
    if nothing has configured the root logger yet.
    """
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=level, format=_FORMAT)
    root.setLevel(level)
