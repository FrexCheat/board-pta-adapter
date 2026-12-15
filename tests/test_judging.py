import pytest
from loguru import logger

from adapter.judging import STATUSES, UNKNOWN, _warn_unknown, is_terminal, to_status
from adapter.xcpcio.languages import to_language


@pytest.mark.parametrize(
    ("pta_status", "status"),
    [
        ("ACCEPTED", "ACCEPTED"),
        ("COMPILE_ERROR", "COMPILATION_ERROR"),
        ("SEGMENTATION_FAULT", "RUNTIME_ERROR"),
        ("PARTIAL_ACCEPTED", "WRONG_ANSWER"),
        ("MULTIPLE_ERROR", "WRONG_ANSWER"),
        ("COMPILING", "COMPILING"),
        ("SOMETHING_NEW", UNKNOWN),
    ],
)
def test_pta_status_maps_to_the_board_status(pta_status, status):
    assert to_status(pta_status) == status


@pytest.mark.parametrize("pta_status", ["WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"])
def test_submission_without_a_result_is_not_terminal(pta_status):
    assert not is_terminal(pta_status)


@pytest.mark.parametrize(
    "pta_status",
    [status for status in STATUSES if status not in {"WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"}],
)
def test_every_other_known_status_is_terminal(pta_status):
    assert is_terminal(pta_status)


def test_unknown_status_is_terminal_and_warned_about_once():
    _warn_unknown.cache_clear()
    messages = []
    sink = logger.add(lambda message: messages.append(message.record["message"]), level="WARNING")
    try:
        assert is_terminal("SOMETHING_NEW")
        assert is_terminal("SOMETHING_NEW")
    finally:
        logger.remove(sink)

    assert messages == ["unknown PTA submission status SOMETHING_NEW, treating it as final"]


def test_unknown_compiler_is_not_guessed():
    assert to_language("GXX") == "CPP"
    assert to_language("BRAINFUCK") == UNKNOWN
