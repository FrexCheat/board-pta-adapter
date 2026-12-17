import json
import shutil
import time
from pathlib import Path

from loguru import logger

from adapter.config import load_config
from adapter.pta.client import PTAClientError
from adapter.utils import write_json
from adapter.xcpcio.adapter import XCPCIOAdapter
from adapter.xcpcio.cdp import Event, build_event_feed
from adapter.xcpcio.models import Organization


def _build_runtime():
    config = load_config()
    adapter = XCPCIOAdapter(config)
    adapter.pta_client.verify()
    output_dir = Path(config.require_xcpcio().output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return config, adapter, output_dir


def _write_to_both(output_dir: Path, unfrozen_prefix: str, filename: str, data) -> None:
    write_json(output_dir / filename, data)
    write_json(output_dir / unfrozen_prefix / filename, data)


def _write_cdp_package(output_dir: Path, events: list[Event], organizations: list[Organization]) -> None:
    logos = output_dir / "logos"
    missing = [o.id for o in organizations if not (logos / f"{o.id}.png").is_file()]
    if missing:
        raise FileNotFoundError(f"Missing logos in {logos} for organizations {missing}; generate them first.")

    cdp_dir = output_dir / "cdp"
    shutil.rmtree(cdp_dir, ignore_errors=True)
    cdp_dir.mkdir(parents=True)
    with (cdp_dir / "event-feed.ndjson").open("w", encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    for organization in organizations:
        org_dir = cdp_dir / "organizations" / organization.id
        org_dir.mkdir(parents=True)
        shutil.copy2(logos / f"{organization.id}.png", org_dir / "logo.png")


def generate() -> None:
    logger.info("===> starting to generate static data...")
    _, adapter, output_dir = _build_runtime()
    settings = adapter.settings
    files = {
        "config.json": adapter.get_board_config(),
        "organizations.json": [o.model_dump(by_alias=True, exclude_unset=True) for o in adapter.get_organizations()],
        "team.json": [t.model_dump(by_alias=True, exclude_unset=True) for t in adapter.get_teams()],
    }
    for filename, data in files.items():
        logger.info("generating {}...", filename)
        _write_to_both(output_dir, settings.unfrozen_prefix, filename, data)

    logger.success("===> static data generated successfully.")


def synchronize() -> None:
    logger.info("===> starting to synchronize submissions data...")
    config, adapter, output_dir = _build_runtime()
    unfrozen = config.xcpcio.unfrozen_prefix
    problems = adapter.get_problems()
    while True:
        try:
            logger.info("generating run.json...")
            submissions, submissions_unfrozen = adapter.get_submissions(problems)
            write_json(output_dir / "run.json", [s.model_dump() for s in submissions])
            write_json(output_dir / unfrozen / "run.json", [s.model_dump() for s in submissions_unfrozen])
            logger.success("===> submissions data synchronized successfully.")
        except PTAClientError:
            logger.exception("PTA API unreachable, will retry next cycle.")
        except Exception:
            logger.exception("unexpected error during sync, crashing.")
            raise

        logger.info("sleep for {} seconds before next synchronization...", config.pta.sync_interval)
        time.sleep(config.pta.sync_interval)


def cdp() -> None:
    logger.info("===> starting to generate contest data package...")
    config, adapter, output_dir = _build_runtime()

    problems = adapter.get_problems()
    organizations = adapter.get_organizations()
    languages = adapter.get_languages()
    submissions = adapter.get_all_submissions(problems)
    events = build_event_feed(
        config, list(problems.values()), organizations, adapter.get_teams(), languages, submissions
    )
    _write_cdp_package(output_dir, events, organizations)

    logger.success("===> contest data package generated successfully.")
