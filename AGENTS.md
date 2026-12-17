## Project Overview

board-pta-adapter transforms PTA (Programming Teaching Assistant, pintia.cn) competition data into formats for GPLT and XCPCIO leaderboard display systems. It fetches problem sets and submissions from PTA's API and outputs JSON files consumed by these scoreboard frontends. The GPLT board computes standings itself from `run.json` and `students.json`; the adapter publishes no ranking.

## Build & Development

**Package manager:** `uv` (Python 3.14, hatchling build backend)

```bash
uv sync                    # Install dependencies
uv run gplt-gen            # Generate static GPLT data (contest, students, teams)
uv run gplt-sync           # Continuously sync GPLT submissions (run.json)
uv run xcpcio-gen          # Generate static XCPCIO data (config, organizations, team)
uv run xcpcio-sync         # Continuously sync XCPCIO submissions
uv run xcpcio-cdp          # Generate Contest Data Package (NDJSON event feed)
```

**Linting:**
```bash
uv run ruff check adapter/ tests/     # Lint
uv run ruff format adapter/ tests/    # Format
```

Line length is 120 characters (configured in pyproject.toml).

**Tests:**
```bash
uv run pytest              # Offline: PTA responses are anonymized recordings under tests/fixtures/ (see its README)
```

## Configuration

Copy `config.template.yaml` to `config.yaml` before running. Key fields:
- `pta.pta_session` — PTA session cookie for API auth
- `pta.problem_set_id` — target problem set on PTA
- `pta.request_interval` — seconds between two PTA requests, paging included (default 0.5)
- `pta.refresh_batch` — unjudged submissions re-read per sync cycle (default 30); 0 needs a `pta.full_resync_interval` above 0
- `pta.sync_interval` — polling interval in seconds, above 0
- `pta.full_resync_interval` — seconds between full re-reads of all submissions, to catch rejudged ones; 0 turns it off (default 600)
- `gplt` — `output_dir`, `excel_path`, `sheet_name`, `contest_name`, `start_time`, `end_time`
- `xcpcio` — `output_dir`, `excel_path`, `sheet_name`, `contest_path`, `unfrozen_prefix`, `official_schools`, `contest_name`, `start_time`, `end_time`, `penalty`, `frozen_time`, `balloon_color` (one `#rrggbb` per problem, in problem pool order; its length must match PTA's problem count, checked when reading the problem set), `group`, `extend`
- `xcpcio.extend` holds the rest of the board's config.json (`options`, `medal` and so on), written as it stands; it may set none of the adapter's own keys, nor the board's `problems`/`problem_id`/`balloon_color`/`freeze_time`, nor `options.submission_timestamp_unit`
- Each command needs only its own board section; `pta` is always required. `start_time`/`end_time` are written as `YYYY-MM-DD HH:mm:ss` (Asia/Shanghai unless an offset is given); outputs use millisecond timestamps
- The whole file is checked on load, before a command does anything else. The load fails on a key no model declares (a typo), `pta.sync_interval` not above 0, `pta.refresh_batch` 0 with `pta.full_resync_interval` 0, an `end_time` not after its `start_time`, a `frozen_time` outside 0 to the contest's length, a negative `penalty` or one that is not whole minutes, more than 26 or empty `balloon_color`, a `balloon_color` entry that is not `#rrggbb`, a `group` missing `official` or `unofficial`, an `unfrozen_prefix` that is not one directory name inside `output_dir` (or is `cdp`/`logos`, which `xcpcio-cdp` uses), or an `xcpcio.extend` setting a key the adapter reads or derives

## Architecture

```
config.yaml ──┐
              ▼
gplt/cli.py ───► gplt/adapter.py ───┬─► roster/ ◄── Excel rosters
xcpcio/cli.py ─► xcpcio/adapter.py ─┴─► pta/feed.py ─► pta/client.py ◄── pintia.cn (3 retries, 15s timeout)
       │                                  (xcpcio-cdp skips feed.py and reads all submissions once)
       └─► output/gplt/{contest,students,teams}.json, output/gplt/run.json
           output/xcpcio/{config,organizations,team}.json, output/xcpcio/run.json
           output/xcpcio/<unfrozen_prefix>/{config,organizations,team,run}.json
           output/xcpcio/cdp/event-feed.ndjson, output/xcpcio/cdp/organizations/<id>/logo.png
```

**Source layout (`adapter/`):**
- `config.py` — Pydantic config models (`Config`, `PTAConfig`, `ContestClock`, `GPLTConfig`, `XCPCIOConfig`) and the YAML loader `load_config`
- `utils.py` — `write_json` shared by both CLIs (writes a temporary file, then renames it over the target), the contest time zone (`CONTEST_TIMEZONE`), `format_ms_to_time` and `calc_ms_time_diff`
- `pta/` — `client.py` (`PTAClient`, `PTAClientError`, `PTAFatalError`: paging, pacing, retries; `fetch_problems` reads PTA problem metadata), `feed.py` (`SubmissionFeed`: incremental state, `is_terminal` and warning on an unknown PTA status), `models.py` (API responses, `SubmissionRecord`, `SubmissionPage`, `STATUSES` PTA status → XCPCIO status and CDP judgement ID)
- `roster/` — Excel input: `cells.py` (`read_rows`, `RosterError`), `gplt.py` (`read_gplt_roster`), `xcpcio.py` (`read_xcpcio_roster`)
- `gplt/` — `cli.py` (entry points, own `_build_runtime()`), `adapter.py` (`GPLTAdapter`; `get_problems` adapts PTA problems to its `Problem` id/label/score), `models.py` (output schemas)
- `xcpcio/` — `cli.py` (entry points, own `_build_runtime()`; `cdp` builds and writes the package in one pass), `adapter.py` (`XCPCIOAdapter`; `get_problems` adapts PTA problems to its `Problem` id/ordinal/name/label/rgb and checks the `balloon_color` count; `get_languages` reads `problemSetConfig.compilers` from the problem set), `cdp.py` (`build_event_feed`, `JUDGEMENT_ID_BY_STATUS`), `models.py` (output schemas, `Submission.to_status` PTA status → XCPCIO status)

**Error handling:**
- One-shot commands (`generate`, `cdp`): no try/except — failures crash with a natural traceback
- Long-running loops (`synchronize`): catch `PTAClientError` (network errors, timeouts, HTTP 5xx and 429, non-JSON bodies) to retry next cycle; all other exceptions crash the process, `PTAFatalError` (any other HTTP 4xx, e.g. an expired `PTASession`, or a 404 re-reading a submission, which PTA does not delete) included, because retrying cannot help
- `xcpcio-cdp` fails if an organization logo is missing at `<output_dir>/logos/<organization_id>.png`
- `PTAClient` and `SubmissionFeed` do no I/O when constructed
- Unexpected input stops the run rather than being patched over: config.yaml is checked on load, rosters and PTA's problem list before any file is written, a submission made before `start_time` raises `ValueError` (the sync loops crash on it too), and so does one for a problem the contest does not list. No time is ever negative: `calc_ms_time_diff` rejects a negative duration

**Submission sync:**
- `SubmissionFeed.poll()` reads the full list on the first call, then only submissions newer than the newest one seen (`after` cursor), then re-reads up to `pta.refresh_batch` submissions PTA had not finished judging (`/api/submissions/<id>`), the longest-unread first. A re-read that fails with `PTAClientError` ends that cycle's re-reads and goes to the back of the queue; the cycle still writes its files
- Not finished: `WAITING`, `PENDING`, `JUDGING`, `COMPILING`, `RUNNING`. A status `STATUSES` does not list counts as finished and is logged once as a warning
- Every `pta.full_resync_interval` seconds the full list replaces the state, which corrects rejudged submissions; a failed resync keeps the old state. State is in memory only, so a restart reads everything again
- PTA lists newest first, serves at most 200 per page (more is silently cut to 100) and needs `Accept: application/json` (it answers protobuf otherwise); `before`/`after` take any submission id
- Preview submissions (`previewSubmission`) are not contest entries and never leave the client; their ids still move the cursor
- `xcpcio-cdp` reads the full list once and does not use the feed

**Data conventions:**
- Organization IDs are the first 8 chars of the MD5 hash of the school name
- Both boards identify a problem by the problem pool index - 1 as a string, both in problem lists and on submissions (the CDP's `problems` events and submission `problem_id` too); PTA's own problem id only looks up which contest problem a submission belongs to
- `start_time`/`end_time` of the `gplt` and `xcpcio` sections in config.yaml are written as `YYYY-MM-DD HH:mm:ss` (Asia/Shanghai unless an offset is given); outputs use millisecond timestamps. config.yaml is the contest's only clock — PTA's own start/end are not used
- GPLT `run.json` lists every submission as `{id, student_id, problem_id, timestamp, status, score}`: one student's own submission, PTA's own `status` and `score` (the board scores a student's problem by their best `score`), `problem_id` the pool index - 1 as a string, `timestamp` in milliseconds since `gplt.start_time`. A submission before the start is an error; later ones are kept, not clipped to the contest window. `student_id` matches `students.json`, whose rows carry the team
- GPLT `contest.json` carries `title` from `gplt.contest_name`, `start_time` and `end_time` in milliseconds; its `problems` are in problem pool order, `id` the pool index - 1 as a string, `label` PTA's own label (fallback `7-<problemPoolIndex>` when PTA leaves it blank)
- XCPCIO `config.json` is the `xcpcio` section's board keys (`contest_name`, `start_time` and `end_time` in milliseconds, `penalty`, `frozen_time`, `group`), `problems` from PTA's problem set (`id` is the pool index - 1 as a string, `label` is A, B, … in problem pool order, `balloon_color.background_color` is the configured color, the problem count matched against `balloon_color`), then `xcpcio.extend` as written, with `options.submission_timestamp_unit: millisecond` added. `group` must name `official` and `unofficial`
- XCPCIO `run.json` lists submissions as `{id, team_id, problem_id, timestamp, status, language}` with `problem_id` the pool index - 1 as a string. `output_dir/run.json` marks submissions after freeze time as `"FROZEN"`; `<output_dir>/<unfrozen_prefix>/run.json` gets the same submissions with their unfrozen statuses
- Team group classification is driven by `xcpcio.official_schools` in config; every school it lists needs a team in the roster
- PTA status codes are mapped to XCPCIO equivalents (e.g., `PARTIAL_ACCEPTED` → `WRONG_ANSWER`); a submission's language is its PTA compiler code as is, and the languages the CDP declares come from `problemSetConfig.compilers` of the problem set; in the CDP, submissions not judged yet get a `submissions` event but no `judgements` event
- CDP problems: `id` is the problem pool index - 1 as a string, `label` is A, B, … in `problemPoolIndex` order (PTA's own label is not read), `rgb` is the problem's `balloon_color` from config
- `xcpcio-cdp` writes `cdp/event-feed.ndjson` and `cdp/organizations/<id>/logo.png`, copying logos from `<output_dir>/logos/<id>.png` for every organization
- Roster columns are read by position (header text is not checked); a row missing a required cell, or repeating a GPLT 学号 or an XCPCIO 账号, fails the read, listing every bad row
- A team's XCPCIO `location` is `<room>-<seat>` only when both cells are filled; otherwise the field is omitted
- Every command probes PTA on start-up
