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
- `roster/` — Excel input: `read_gplt_roster`, `read_xcpcio_roster`, `RosterError` (cell normalization lives in `cells.py`)
- `gplt/` — `cli.py` (entry points, own `_build_runtime()`), `adapter.py` (`GPLTAdapter`), `models.py` (output schemas)
- `xcpcio/` — `cli.py` (entry points incl. `cdp`, own `_build_runtime()`), `adapter.py` (`XCPCIOAdapter`), `models.py`, `timefmt.py` (CDP time formatting)

**Error handling:**
- One-shot commands (`generate`, `cdp`): no try/except — failures crash with a natural traceback
- Long-running loops (`synchronize`): catch `PTAClientError` to retry on network/API failures; all other exceptions crash the process

**Data conventions:**
- Organization IDs are the first 8 chars of the MD5 hash of the school name
- Contest times are milliseconds; relative timestamps calculated from contest start
- Frozen scoreboard: submissions after freeze time are marked "FROZEN"; the unfrozen variant omits this
- Team group classification is driven by `xcpcio.official_schools` in config
- PTA language/status codes are mapped to XCPCIO equivalents (e.g., `GXX` → `CPP`, `WRONG_ANSWER` → `WA`)
- PTA serializes scores as floats (`290.0`); common-rankings' `problemScoreByProblemSetProblemId` maps problem IDs to plain numbers and lists only problems the user submitted to
- GPLT ranks are positional across pages; PTA's own `rank` field restarts tie groups at page boundaries and is not used
- Problems without a custom PTA label get PTA's display label `<type ordinal>-<problem pool index>` (e.g. `7-1`)
- Submission pagination (`before` = last submission ID) stops when PTA reports `hasBefore: false`
- A roster is the Excel sheet of teams or students; `adapter.roster` owns both sheet schemas (columns are read by position, header text is not checked) and hands the adapters typed rows, never DataFrames
- Every roster cell is trimmed once: blank cells are `None`, whole-number floats lose their `.0` (`12.0` → `12`); entirely blank rows are skipped
- A row missing a required cell fails the whole read with one `RosterError` listing every bad row as `sheet '<name>' row <N>: <column> is required` (N is the row Excel shows; the header is row 1)
- A team's XCPCIO `location` is `<room>-<seat>` only when both cells are filled; otherwise the field is omitted
- `PTAClient` does no I/O on construction; `verify()` probes PTA, and every command except `xcpcio-gen` calls it on start-up (`xcpcio-gen` runs offline)
