"""
telemetry.py - Optional, behavior-neutral decision logging for offline analysis.

OFF by default (LOG_ENABLED=False). When an analysis harness enables it, the
evaluator and opportunity engine append compact records of every decision
(chosen task, rejected groups, PASS reasons, movement targets) to LOG_BUFFER.

Nothing here can change agent decisions: the hooks only ever call .append().
"""

LOG_ENABLED = False
LOG_BUFFER = []


def log(entry) -> None:
    if LOG_ENABLED:
        LOG_BUFFER.append(entry)


def reset() -> None:
    LOG_BUFFER.clear()
