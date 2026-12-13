from typing import NamedTuple


class Verdict(NamedTuple):
    status: str  # XCPCIO run.json status
    judgement_id: str | None  # CDP judgement type; None while the submission is unjudged


# PTA submission status → XCPCIO status → CDP judgement type.
VERDICTS = {
    "WAITING": Verdict("WAITING", None),
    "PENDING": Verdict("PENDING", None),
    "JUDGING": Verdict("JUDGING", None),
    "RUNNING": Verdict("RUNNING", None),
    "ACCEPTED": Verdict("ACCEPTED", "AC"),
    "WRONG_ANSWER": Verdict("WRONG_ANSWER", "WA"),
    "COMPILE_ERROR": Verdict("COMPILATION_ERROR", "CE"),
    "RUNTIME_ERROR": Verdict("RUNTIME_ERROR", "RTE"),
    "SEGMENTATION_FAULT": Verdict("RUNTIME_ERROR", "RTE"),
    "NON_ZERO_EXIT_CODE": Verdict("RUNTIME_ERROR", "RTE"),
    "FLOAT_POINT_EXCEPTION": Verdict("RUNTIME_ERROR", "RTE"),
    "TIME_LIMIT_EXCEEDED": Verdict("TIME_LIMIT_EXCEEDED", "TLE"),
    "MEMORY_LIMIT_EXCEEDED": Verdict("MEMORY_LIMIT_EXCEEDED", "MLE"),
    "OUTPUT_LIMIT_EXCEEDED": Verdict("OUTPUT_LIMIT_EXCEEDED", "OLE"),
    "PRESENTATION_ERROR": Verdict("PRESENTATION_ERROR", "PE"),
}

# PTA compiler → XCPCIO language.
LANGUAGES = {
    "GCC": "C",
    "CLANG": "C",
    "MODERN_GCC": "C",
    "GXX": "CPP",
    "CLANGXX": "CPP",
    "PYPY3": "PYTHON",
    "PYTHON3": "PYTHON",
    "PYTHON2": "PYTHON",
    "JAVAC": "JAVA",
}

UNKNOWN = "UNKNOWN"

# Judgement types and languages the CDP declares, in declaration order.
JUDGEMENT_TYPES = {
    verdict.judgement_id: verdict.status for verdict in VERDICTS.values() if verdict.judgement_id is not None
}
JUDGEMENT_ID_BY_STATUS = {verdict.status: verdict.judgement_id for verdict in VERDICTS.values()}
LANGUAGE_IDS = list(dict.fromkeys(LANGUAGES.values()))


def to_status(pta_status: str) -> str:
    verdict = VERDICTS.get(pta_status)
    return verdict.status if verdict else UNKNOWN


def to_language(pta_compiler: str) -> str:
    return LANGUAGES.get(pta_compiler, UNKNOWN)
