"""
telemetry.py - Optional, behavior-neutral decision logging for offline analysis.

OFF by default (LOG_ENABLED=False). Enable via the env var KAGG_TELEMETRY=1
(before any agent import) or by calling set_enabled(True) at runtime. When
enabled, the evaluator, opportunity engine, and market manager append compact
records of every decision to LOG_BUFFER.

Nothing here can change agent decisions: the hooks only ever call .append().
"""

import os

LOG_ENABLED = os.environ.get("KAGG_TELEMETRY", "") == "1"
LOG_BUFFER = []


def set_enabled(enabled: bool) -> None:
    global LOG_ENABLED
    LOG_ENABLED = bool(enabled)


def log(entry) -> None:
    if LOG_ENABLED:
        LOG_BUFFER.append(entry)


def reset() -> None:
    LOG_BUFFER.clear()
