from functools import cache

from loguru import logger

UNKNOWN = "UNKNOWN"

# PTA submission status → XCPCIO status.
STATUSES = {
    "WAITING": "WAITING",
    "PENDING": "PENDING",
    "JUDGING": "JUDGING",
    "COMPILING": "COMPILING",
    "RUNNING": "RUNNING",
    "ACCEPTED": "ACCEPTED",
    "WRONG_ANSWER": "WRONG_ANSWER",
    "PARTIAL_ACCEPTED": "WRONG_ANSWER",
    "MULTIPLE_ERROR": "WRONG_ANSWER",
    "COMPILE_ERROR": "COMPILATION_ERROR",
    "RUNTIME_ERROR": "RUNTIME_ERROR",
    "SEGMENTATION_FAULT": "RUNTIME_ERROR",
    "NON_ZERO_EXIT_CODE": "RUNTIME_ERROR",
    "FLOAT_POINT_EXCEPTION": "RUNTIME_ERROR",
    "TIME_LIMIT_EXCEEDED": "TIME_LIMIT_EXCEEDED",
    "MEMORY_LIMIT_EXCEEDED": "MEMORY_LIMIT_EXCEEDED",
    "OUTPUT_LIMIT_EXCEEDED": "OUTPUT_LIMIT_EXCEEDED",
    "PRESENTATION_ERROR": "PRESENTATION_ERROR",
}

# PTA statuses of a submission that has no result yet.
NON_TERMINAL = frozenset({"WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"})


def to_status(pta_status: str) -> str:
    return STATUSES.get(pta_status, UNKNOWN)


def is_terminal(pta_status: str) -> bool:
    """Whether PTA is done judging. A status this module does not know counts as done, so it is never re-polled."""
    if pta_status in NON_TERMINAL:
        return False
    if pta_status not in STATUSES:
        _warn_unknown(pta_status)
    return True


@cache
def _warn_unknown(pta_status: str) -> None:
    logger.warning("unknown PTA submission status {}, treating it as final", pta_status)
