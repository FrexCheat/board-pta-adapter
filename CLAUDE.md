# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

board-pta-adapter transforms PTA (Programming Teaching Assistant, pintia.cn) competition data into formats for GPLT and XCPCIO leaderboard display systems. It fetches problem sets, submissions, and rankings from PTA's API and outputs JSON files consumed by these scoreboard frontends.

## Build & Development

**Package manager:** `uv` (Python 3.13, hatchling build backend)

```bash
uv sync                    # Install dependencies
uv run gplt-gen            # Generate static GPLT data (contest, students, teams)
uv run gplt-sync           # Continuously sync GPLT rankings
uv run xcpcio-gen          # Generate static XCPCIO data (config, orgs, teams)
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
uv run pytest              # Offline: PTA responses are anonymized recordings under tests/fixtures/
```

## Configuration

Copy `config.template.yaml` to `config.yaml` before running. Key fields:
- `pta.pta_session` — PTA session cookie for API auth
- `pta.problem_set_id` — target problem set on PTA
- `sync_interval` — polling interval in seconds (default 15)
- `gplt`/`xcpcio` sections — output dirs, Excel template paths, contest parameters

## Architecture

```
config.yaml ──┐
              ▼
gplt/cli.py ───► gplt/adapter.py ───┬─► roster/ ◄── Excel rosters
xcpcio/cli.py ─► xcpcio/adapter.py ─┴─► pta/client.py ◄── pintia.cn (3 retries, 15s timeout)
       │
       └─► output/gplt/*.json, output/xcpcio/*.json
           output/xcpcio/cdp/event-feed.ndjson, output/xcpcio/cdp/organizations
```

**Source layout (`adapter/`):**
- `config.py` — Pydantic config models (`Config`) and the YAML loader `load_config`
- `jsonio.py` — `write_json` shared by both CLIs
- `pta/` — `client.py` (`PTAClient`, `PTAClientError`), `models.py` (API responses)
- `roster/` — Excel input: `read_gplt_roster`, `read_xcpcio_roster`, `RosterError`
- `gplt/` — `cli.py` (entry points, own `_build_runtime()`), `adapter.py` (`GPLTAdapter`), `models.py` (output schemas)
- `xcpcio/` — `cli.py` (entry points, own `_build_runtime()`; `cdp` only writes files), `adapter.py` (`XCPCIOAdapter`), `snapshot.py` (`ContestSnapshot`: clock and problems, built once per run), `cdp.py` (`build_event_feed`), `judging.py` (PTA status/compiler tables), `models.py`, `timefmt.py`

**Error handling:**
- One-shot commands (`generate`, `cdp`): no try/except — failures crash with a natural traceback
- Long-running loops (`synchronize`): catch `PTAClientError` to retry on network/API failures; all other exceptions crash the process

**Data conventions:**
- Organization IDs are the first 8 chars of the MD5 hash of the school name
- XCPCIO `start_time`/`end_time` in config.yaml are written as `YYYY-MM-DD HH:mm:ss` (Asia/Shanghai unless an offset is given); outputs use millisecond timestamps. config.yaml is the contest's only clock — PTA's own start/end are not used
- Frozen scoreboard: submissions after freeze time are marked "FROZEN"; the unfrozen variant omits this
- Team group classification is driven by `xcpcio.official_schools` in config
- PTA language/status codes are mapped to XCPCIO equivalents (e.g., `GXX` → `CPP`, `WRONG_ANSWER` → `WA`); in the CDP, submissions not judged yet get a `submissions` event but no `judgements` event
- GPLT ranks are positional across pages; PTA's own `rank` field is not used
- Roster columns are read by position (header text is not checked); a row missing a required cell fails the read, listing every bad row
- A team's XCPCIO `location` is `<room>-<seat>` only when both cells are filled; otherwise the field is omitted
- Every command except `xcpcio-gen` (offline) probes PTA on start-up
