import time
from collections.abc import Callable
from functools import cache

from loguru import logger

from adapter.pta.client import PTAClient, PTAClientError
from adapter.pta.models import STATUSES, SubmissionRecord

# PTA statuses of a submission that has no result yet.
NON_TERMINAL = frozenset({"WAITING", "PENDING", "JUDGING", "COMPILING", "RUNNING"})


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


class SubmissionFeed:
    """The contest's submissions, kept current by reading only what is new.

    Each `poll()` fetches the submissions newer than the last one seen, then re-reads submissions PTA had not
    finished judging. Every `full_resync_interval` seconds the whole list is read again, so rejudged submissions
    are corrected too. State lives in memory only: a restart starts with a full read.
    """

    def __init__(
        self,
        client: PTAClient,
        *,
        refresh_batch: int,
        full_resync_interval: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._refresh_batch = refresh_batch
        self._full_resync_interval = full_resync_interval
        self._clock = clock
        self._submissions: dict[str, SubmissionRecord] = {}
        self._cursor: str | None = None  # id of the newest submission seen
        self._pending: set[str] = set()  # ids PTA had not finished judging when last read
        self._last_read: dict[str, int] = {}  # id → sequence number of its latest read, failed re-reads included
        self._reads = 0
        self._resynced_at: float | None = None

    def poll(self) -> list[SubmissionRecord]:
        """The current submissions, newest first.

        Raises PTAClientError when the first full read or the read of newer submissions fails. A failed resync keeps
        what was read so far; a failed re-read ends this poll's re-reads and goes to the back of the queue.
        """
        if self._cursor is None or self._resync_due():
            try:
                self._resync()
            except PTAClientError:
                if self._cursor is None:
                    raise
                logger.exception("full resync failed, keeping the submissions read so far")
        # After a resync this also picks up what arrived while the full list was being read.
        if self._cursor is not None:
            self._pull_new(self._cursor)
        self._refresh_pending()
        return sorted(self._submissions.values(), key=lambda submission: int(submission.id), reverse=True)

    def _resync_due(self) -> bool:
        return (
            self._full_resync_interval > 0
            and self._resynced_at is not None
            and self._clock() - self._resynced_at >= self._full_resync_interval
        )

    def _resync(self) -> None:
        full = self._client.fetch_all_submissions()
        self._submissions = {}
        self._pending = set()
        self._last_read = {}
        for submission in full.submissions:
            self._store(submission)
        self._cursor = full.newest_id
        self._resynced_at = self._clock()

    def _pull_new(self, cursor: str) -> None:
        page = self._client.fetch_submissions_after(cursor)
        for submission in page.submissions:
            self._store(submission)
        self._cursor = page.newest_id

    def _refresh_pending(self) -> None:
        # Longest unread first, so a submission stuck in JUDGING cannot starve the others of the batch.
        for submission_id in sorted(self._pending, key=self._last_read.__getitem__)[: self._refresh_batch]:
            try:
                submission = self._client.fetch_submission(submission_id)
            except PTAClientError:
                # Stop rather than wait out the retries of every read left, so the poll still returns promptly.
                self._mark_read(submission_id)  # to the back of the queue
                logger.exception("re-reading submission {} failed, the rest of the batch waits", submission_id)
                return
            self._store(submission)

    def _store(self, submission: SubmissionRecord) -> None:
        self._mark_read(submission.id)
        self._submissions[submission.id] = submission
        if is_terminal(submission.status):
            self._pending.discard(submission.id)
        else:
            self._pending.add(submission.id)

    def _mark_read(self, submission_id: str) -> None:
        self._reads += 1
        self._last_read[submission_id] = self._reads
