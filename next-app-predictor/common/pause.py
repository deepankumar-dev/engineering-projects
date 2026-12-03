"""Pause/stop switch. Plain flag files, so it works from any terminal, script, or shortcut.

    PAUSED exists -> logger records nothing (it doesn't even look at the foreground app)
    STOP exists   -> logger flushes and exits
"""
import config


def _touch(path):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.touch()


def pause():
    _touch(config.PAUSE_FLAG)


def resume():
    config.PAUSE_FLAG.unlink(missing_ok=True)


def is_paused() -> bool:
    return config.PAUSE_FLAG.exists()


def request_stop():
    _touch(config.STOP_FLAG)


def stop_requested() -> bool:
    return config.STOP_FLAG.exists()


def clear_stop():
    config.STOP_FLAG.unlink(missing_ok=True)
