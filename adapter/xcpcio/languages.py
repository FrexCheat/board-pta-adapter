from adapter.judging import UNKNOWN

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

# The languages the CDP declares, in declaration order.
LANGUAGE_IDS = list(dict.fromkeys(LANGUAGES.values()))


def to_language(pta_compiler: str) -> str:
    return LANGUAGES.get(pta_compiler, UNKNOWN)
