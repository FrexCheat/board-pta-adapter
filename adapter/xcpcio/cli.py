import json
import shutil
import time
from pathlib import Path

from loguru import logger

from adapter.config import load_config
from adapter.jsonio import write_json
from adapter.pta.client import PTAClientError
from adapter.xcpcio.adapter import XCPCIOAdapter
from adapter.xcpcio.cdp import Event, build_event_feed
from adapter.xcpcio.models import Organization


def _build_runtime(*, verify_pta: bool = True):
    config = load_config()
    adapter = XCPCIOAdapter(config)
    if verify_pta:
        adapter.pta_client.verify()
    output_dir = Path(config.xcpcio.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return config, adapter, output_dir


def _write_to_both(output_dir: Path, unfrozen_path: str, filename: str, data) -> None:
    write_json(output_dir / filename, data)
    write_json(output_dir / unfrozen_path / filename, data)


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
    config, adapter, output_dir = _build_runtime(verify_pta=False)
    unfrozen = config.xcpcio.unfrozen_path

    logger.info("generating config.json...")
    _write_to_both(output_dir, unfrozen, "config.json", config.xcpcio.config.board_config())

    logger.info("generating organizations.json...")
    organizations = adapter.get_organizations()
    organizations_payload = [o.model_dump(by_alias=True, exclude_unset=True) for o in organizations]
    _write_to_both(output_dir, unfrozen, "organizations.json", organizations_payload)

    logger.info("generating team.json...")
    teams = adapter.get_teams()
    teams_payload = [t.model_dump(by_alias=True, exclude_unset=True) for t in teams]
    _write_to_both(output_dir, unfrozen, "team.json", teams_payload)

    logger.success("===> static data generated successfully.")


def synchronize() -> None:
    logger.info("===> starting to synchronize submissions data...")
    config, adapter, output_dir = _build_runtime()
    unfrozen = config.xcpcio.unfrozen_path
    while True:
        try:
            logger.info("generating run.json...")
            submissions, submissions_unfrozen = adapter.get_submissions(adapter.get_snapshot())
            write_json(output_dir / "run.json", [s.model_dump() for s in submissions])
            write_json(output_dir / unfrozen / "run.json", [s.model_dump() for s in submissions_unfrozen])
            logger.success("===> submissions data synchronized successfully.")
        except PTAClientError:
            logger.exception("PTA API unreachable, will retry next cycle.")
        except Exception:
            logger.exception("unexpected error during sync, crashing.")
            raise

        logger.info("sleep for {} seconds before next synchronization...", config.sync_interval)
        time.sleep(config.sync_interval)


def cdp() -> None:
    logger.info("===> starting to generate contest data package...")
    _, adapter, output_dir = _build_runtime()

    snapshot = adapter.get_snapshot()
    organizations = adapter.get_organizations()
    _, submissions = adapter.get_submissions(snapshot)
    events = build_event_feed(snapshot, organizations, adapter.get_teams(), submissions)
    _write_cdp_package(output_dir, events, organizations)

    logger.success("===> contest data package generated successfully.")
