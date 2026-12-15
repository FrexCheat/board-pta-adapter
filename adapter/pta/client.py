import time
from typing import Any

import requests
from loguru import logger

from adapter.pta.models import (
    ProblemSet,
    ProblemTypes,
    SubmissionDetail,
    SubmissionPage,
    SubmissionRecord,
    Submissions,
)

# PTA serves at most 200 submissions per page; a larger limit is silently cut to 100.
SUBMISSIONS_PAGE_LIMIT = 200


class PTAClientError(RuntimeError):
    """A failure worth retrying: network trouble, timeouts, HTTP 5xx or 429, a body that is not JSON."""


class PTAFatalError(RuntimeError):
    """PTA rejected the request itself (HTTP 4xx other than 429); retrying cannot help."""


class PTAClient:
    API_ROOT = "https://pintia.cn/api"
    REQUEST_TIMEOUT_SECONDS = 15
    MAX_RETRIES = 3
    RETRY_SLEEP_SECONDS = 2

    def __init__(self, pta_session: str, problem_set_id: str, request_interval: float = 0.5) -> None:
        self.pta_session = pta_session
        self.problem_set_id = problem_set_id
        self.request_interval = request_interval
        self._last_request_at: float | None = None
        self.session = requests.Session()
        self.session.cookies.update({"PTASession": self.pta_session})
        self.session.headers.update(
            {
                "Content-Type": "application/json;charset=UTF-8",
                "Accept": "application/json;charset=UTF-8",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0"
                ),
            }
        )

    def verify(self) -> None:
        """Fail fast when PTA is unreachable or the session is rejected."""
        self._get(f"/problem-sets/{self.problem_set_id}")

    def _pace(self) -> None:
        """Keep `request_interval` seconds between the starts of two requests."""
        if self._last_request_at is not None:
            wait = self.request_interval - (time.monotonic() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
        self._last_request_at = time.monotonic()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.API_ROOT}{path}"
        last_error: requests.RequestException | None = None

        for attempt in range(1, self.MAX_RETRIES + 1):
            self._pace()
            try:
                response = self.session.get(url, params=params, timeout=self.REQUEST_TIMEOUT_SECONDS)
                status = response.status_code
                if 400 <= status < 500 and status != 429:
                    detail = response.content[:200].decode("utf-8", errors="replace")
                    raise PTAFatalError(f"PTA rejected {url}: HTTP {status} {detail}")
                response.raise_for_status()
                payload = response.json()
                self.session.cookies.update(response.cookies)
                return payload
            except requests.RequestException as exc:
                last_error = exc
                if attempt == self.MAX_RETRIES:
                    break

                logger.warning(
                    "PTA request failed on attempt {attempt}/{max_retries}: {path}. Retrying in {sleep}s.",
                    attempt=attempt,
                    max_retries=self.MAX_RETRIES,
                    path=path,
                    sleep=self.RETRY_SLEEP_SECONDS,
                )
                time.sleep(self.RETRY_SLEEP_SECONDS)

        raise PTAClientError(f"Failed to fetch PTA API after {self.MAX_RETRIES} attempts: {url}") from last_error

    def fetch_problem_set(self) -> ProblemSet:
        payload = self._get(f"/problem-sets/{self.problem_set_id}")
        return ProblemSet.model_validate(payload)

    def fetch_problems(self) -> ProblemTypes:
        """The problem set's problems and their metadata, as PTA reports them."""
        payload = self._get(f"/problem-sets/{self.problem_set_id}/problem-types")
        return ProblemTypes.model_validate(payload)

    def fetch_submission(self, submission_id: str) -> SubmissionRecord:
        payload = SubmissionDetail.model_validate(self._get(f"/submissions/{submission_id}"))
        return SubmissionRecord.from_wire(payload.submission, payload.studentUser.studentNumber)

    def fetch_all_submissions(self) -> SubmissionPage:
        """Every submission, paging back from the newest; `newest_id` is the cursor for `fetch_submissions_after`."""
        submissions: list[SubmissionRecord] = []
        first = page = self._fetch_submissions_page()
        while True:
            submissions.extend(page.submissions)
            if not page.has_before or page.oldest_id is None:
                return SubmissionPage(submissions, first.newest_id, page.oldest_id, False, first.has_after)
            page = self._fetch_submissions_page(before=page.oldest_id)

    def fetch_submissions_after(self, cursor: str) -> SubmissionPage:
        """Every submission newer than `cursor`; `newest_id` is the next cursor (`cursor` when nothing is new)."""
        submissions: list[SubmissionRecord] = []
        newest_id = cursor
        while True:
            page = self._fetch_submissions_page(after=newest_id)
            submissions.extend(page.submissions)
            if page.newest_id is None:
                return SubmissionPage(submissions, newest_id, None, True, False)
            newest_id = page.newest_id
            if not page.has_after:
                return SubmissionPage(submissions, newest_id, None, True, False)

    def _fetch_submissions_page(self, before: str | None = None, after: str | None = None) -> SubmissionPage:
        # requests leaves None-valued params out of the query string.
        params = {"before": before, "after": after, "limit": SUBMISSIONS_PAGE_LIMIT, "filter": "{}"}
        payload = Submissions.model_validate(self._get(f"/problem-sets/{self.problem_set_id}/submissions", params))
        # Cursors come from the raw page; preview submissions (the setters' own trials) are not contest entries.
        ids = [submission.id for submission in payload.submissions]
        return SubmissionPage(
            submissions=[
                SubmissionRecord.from_wire(
                    submission,
                    payload.studentUserById[payload.examMemberByUserId[submission.userId].studentUserId].studentNumber,
                )
                for submission in payload.submissions
                if not submission.previewSubmission
            ],
            newest_id=max(ids, key=int, default=None),
            oldest_id=min(ids, key=int, default=None),
            has_before=payload.hasBefore,
            has_after=payload.hasAfter,
        )
