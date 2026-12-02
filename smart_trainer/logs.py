"""Logging setup: a size-rotated file in the app folder, or the console."""

from __future__ import annotations

import logging
from pathlib import Path

from smart_trainer import config

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_MAX_BYTES = 1_000_000  # rotate the log file at ~1 MB
APP_LOGGER = "smart_trainer"  # parent of every module's logger in the app
LOG_BACKUPS = 5  # keep smart-trainer.log.1 … .5
# force=True: fit_tool calls logging.basicConfig when it's imported (fit_tool/utils/logging.py),
# leaving the root logger with a WARNING-level handler; without force our basicConfig would
# then do nothing and every info message (devices connecting, sync) would be dropped.


def log_path() -> Path:
    """Location of the log file.

    Returns:
        Path: Path to ``logs/smart-trainer.log`` inside the app directory.
    """
    return config.APP_DIR / "logs" / "smart-trainer.log"


def setup_logging(to_file: bool, debug: bool = False) -> Path | None:
    """Log either to a size-rotated file in the app directory or to the console.

    Replaces any logging set up before, by the app or by a library.

    Args:
        to_file (bool): Write to the rotating log file (e.g. in the native app, which
            has no console) instead of the console (stderr).
        debug (bool): Also log the app's own debug messages, such as each trainer command.
            Libraries stay at info: bleak alone would bury them.

    Returns:
        Path | None: The log file path, or ``None`` when logging to the console.
    """
    logging.getLogger(APP_LOGGER).setLevel(logging.DEBUG if debug else logging.NOTSET)
    if not to_file:
        logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, force=True)
        return None
    from logging.handlers import RotatingFileHandler

    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.basicConfig(level=logging.INFO, handlers=[file_handler], force=True)
    return path
