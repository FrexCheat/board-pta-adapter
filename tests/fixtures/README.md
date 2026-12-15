# Fixtures

PTA response bodies served by `FakePTA` (see `conftest.py`). Recorded bodies were read with GET requests from a
finished GPLT problem set and anonymized: users, students, problems and submissions get fixed fake ids, names are
replaced, and times are shifted to the template contest's day.

Where a test needs a state the finished contest cannot show, the recording was changed by hand, or the test changes it
in memory. The changes:

| File | Change |
| --- | --- |
| `gplt/submissions_page1.json` | `hasBefore` set to `false`, so the last page ends the walk back. |
| `gplt/submissions_after.json` | Submission `...08` set to `PENDING` with score 0 (recorded: `ACCEPTED`, 20); submission `...07` set to `previewSubmission: true`. |
| `gplt/submission_detail.json` | Recorded `/api/submissions/<id>` of submission `...08`, without `publicCases`, `hints`, `judgeResponseContents` and `submissionDetails`. |

Unchanged recordings: `gplt/submissions_page0.json`, `pta/submissions_after_empty.json` (an `after` cursor with
nothing newer), `pta/problem_set_not_found.json` (HTTP 404), and the files under `xcpc/` and the problem set and
problem type bodies under `gplt/`.
