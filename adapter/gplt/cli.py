import time
from pathlib import Path

from loguru import logger

from adapter.config import load_config
from adapter.gplt.adapter import GPLTAdapter
from adapter.jsonio import write_json
from adapter.pta.client import PTAClientError


def _build_runtime():
    config = load_config()
    adapter = GPLTAdapter(config)
    adapter.pta_client.verify()
    output_dir = Path(config.require_gplt().output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return config, adapter, output_dir


def generate() -> None:
    logger.info("===> starting to generate static data...")
    _, adapter, output_dir = _build_runtime()
    # Build every file before writing any, so bad PTA data or a bad roster leaves the previous files in place.
    files = {
        "contest.json": adapter.get_contest().model_dump(),
        "students.json": [s.model_dump(by_alias=True, exclude_none=True) for s in adapter.get_students()],
        "teams.json": [t.model_dump(by_alias=True, exclude_none=True) for t in adapter.get_teams()],
    }
    for filename, data in files.items():
        logger.info("generating {}...", filename)
        write_json(output_dir / filename, data)

    logger.success("===> static data generated successfully.")


def synchronize() -> None:
    logger.info("===> starting to synchronize submissions data...")
    config, adapter, output_dir = _build_runtime()
    while True:
        try:
            logger.info("generating run.json...")
            submissions = adapter.get_submissions()
            write_json(output_dir / "run.json", [submission.model_dump() for submission in submissions])
            logger.success("===> submissions data synchronized successfully.")
        except PTAClientError:
            logger.exception("PTA API unreachable, will retry next cycle.")
        except Exception:
            logger.exception("unexpected error during sync, crashing.")
            raise

        logger.info("sleep for {} seconds before next synchronization...", config.sync_interval)
        time.sleep(config.sync_interval)
