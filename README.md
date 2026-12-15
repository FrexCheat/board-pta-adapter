# board-pta-adapter

Transform PTA (pintia.cn) competition data into formats for GPLT and XCPCIO leaderboard display systems.

## Architecture

```
config.yaml ──┐
              ▼
gplt/cli.py ───► gplt/adapter.py ───┬─► roster/ ◄── Excel rosters
xcpcio/cli.py ─► xcpcio/adapter.py ─┴─► pta/feed.py ─► pta/client.py ◄── pintia.cn (3 retries, 15s timeout)
       │                                  (xcpcio-cdp skips feed.py and reads all submissions once)
       └─► output/gplt/*.json, output/xcpcio/*.json, output/xcpcio/<unfrozen_prefix>/*.json
           output/xcpcio/cdp/event-feed.ndjson, output/xcpcio/cdp/organizations
```

## Build & Development

**Package manager:** `uv` (Python 3.14)

```bash
uv sync                    # Install dependencies
uv run gplt-gen            # Generate static GPLT data (contest, students, teams)
uv run gplt-sync           # Continuously sync GPLT submissions (run.json)
uv run xcpcio-gen          # Generate static XCPCIO data (config, orgs, teams)
uv run xcpcio-sync         # Continuously sync XCPCIO submissions
uv run xcpcio-cdp          # Generate Contest Data Package (NDJSON event feed)
```

**Linting:**
```bash
uv run ruff check adapter/ tests/     # Lint
uv run ruff format adapter/ tests/    # Format
```

**Tests:**
```bash
uv run pytest              # Offline: PTA responses are anonymized recordings under tests/fixtures/
```
