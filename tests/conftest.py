from pathlib import Path

import pytest
import requests

from adapter.config import Config, load_config
from adapter.pta.client import PTAClient

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROBLEM_SET_ID = "1000000000000000000"


class FakePTA:
    """Serves recorded PTA response bodies by request path and query; an unrouted request fails the test."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, frozenset[tuple[str, str]]], tuple[int, bytes]] = {}

    def route(self, path: str, fixture: str, status: int = 200, **query) -> None:
        key = (f"/problem-sets/{PROBLEM_SET_ID}{path}", _query_key(query))
        self.routes[key] = (status, (FIXTURES / fixture).read_bytes())

    def get(self, url: str, params=None, timeout=None) -> requests.Response:
        status, body = self.routes[(url.removeprefix(PTAClient.API_ROOT), _query_key(params or {}))]
        response = requests.Response()
        response.status_code = status
        response._content = body
        response.url = url
        return response


def _query_key(query) -> frozenset[tuple[str, str]]:
    # requests leaves None-valued params out of the query string.
    return frozenset((key, str(value)) for key, value in query.items() if value is not None)


@pytest.fixture
def config() -> Config:
    config = load_config(ROOT / "config.template.yaml")
    config.pta.problem_set_id = PROBLEM_SET_ID
    # The recorded XCPCIO problem set has two problems; the template lists twelve.
    config.xcpcio.config.problem_id = config.xcpcio.config.problem_id[:2]
    config.xcpcio.config.balloon_color = config.xcpcio.config.balloon_color[:2]
    return config


@pytest.fixture
def pta(monkeypatch) -> FakePTA:
    fake = FakePTA()
    monkeypatch.setattr(requests.Session, "get", lambda session, url, **kwargs: fake.get(url, **kwargs))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return fake
