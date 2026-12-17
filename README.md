# board-pta-adapter

Transform PTA (pintia.cn) competition data into formats for GPLT and XCPCIO leaderboard display systems. The adapter fetches problem sets and submissions from PTA's API and writes JSON files consumed by the scoreboards; the boards compute standings themselves.

## Configuration

Copy `config.template.yaml` to `config.yaml` and fill in the sections needed by your commands. The whole file is validated on load, so unknown keys and invalid values fail before any output is written.

- `pta` (required): `pta_session`, `problem_set_id`, `request_interval`, `refresh_batch`, `sync_interval`, `full_resync_interval`.
- `gplt`: `output_dir`, `excel_path`, `sheet_name`, `contest_name`, `start_time`, `end_time`.
- `xcpcio`: `output_dir`, `excel_path`, `sheet_name`, `contest_path`, `unfrozen_prefix`, `official_schools`, `contest_name`, `start_time`, `end_time`, `penalty`, `frozen_time`, `balloon_color`, `group`, and `extend` (passed through to the board's `config.json`).

`start_time`/`end_time` are written as `YYYY-MM-DD HH:mm:ss` (Asia/Shanghai unless an offset is given). `balloon_color` has one `#rrggbb` colour per problem in problem pool order, and `xcpcio.group` must name `official` and `unofficial`.

## Commands

```bash
uv run gplt-gen            # Generate static GPLT data: contest.json, students.json, teams.json
uv run gplt-sync           # Continuously sync GPLT submissions: run.json
uv run xcpcio-gen          # Generate static XCPCIO data: config.json, organizations.json, team.json
uv run xcpcio-sync         # Continuously sync XCPCIO submissions: run.json (frozen and unfrozen)
uv run xcpcio-cdp          # Generate Contest Data Package: event-feed.ndjson and organization logos
```

Each command reads `config.yaml` from the working directory and probes PTA on start-up. `xcpcio-cdp` expects organization logos at `<xcpcio.output_dir>/logos/<organization_id>.png`.

## Architecture

```
config.yaml ──┐
              ▼
gplt/cli.py ───► gplt/adapter.py ───┬─► roster/ ◄── Excel rosters
xcpcio/cli.py ─► xcpcio/adapter.py ─┴─► pta/feed.py ─► pta/client.py ◄── pintia.cn (3 retries, 15s timeout)
       │
       └─► output/gplt/{contest,students,teams,run}.json
           output/xcpcio/{config,organizations,team,run}.json
           output/xcpcio/<unfrozen_prefix>/{config,organizations,team,run}.json
           output/xcpcio/cdp/event-feed.ndjson, output/xcpcio/cdp/organizations/<id>/logo.png
```

## Build & Development

**Package manager:** `uv` (Python 3.14, hatchling build backend)

```bash
uv sync                    # Install dependencies
```

**Linting:**
```bash
uv run ruff check adapter/ tests/     # Lint
uv run ruff format adapter/ tests/    # Format
```

**Tests:**
```bash
uv run pytest              # Offline: PTA responses are anonymized recordings under tests/fixtures/ (see its README)
```
