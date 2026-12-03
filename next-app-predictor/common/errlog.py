"""Status/error log, so a crash under pythonw (no console) leaves a trace.

Rule: this file receives lifecycle messages and exception tracebacks ONLY. Never pass app names,
timestamps of activity, or events to it. (Tracebacks show source lines, not variable values.)
"""
import logging
import logging.handlers

import config


def get_logger() -> logging.Logger:
    log = logging.getLogger("npp")
    if not log.handlers:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            config.ERROR_LOG, maxBytes=512_000, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log
