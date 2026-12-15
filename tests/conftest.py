import json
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
        self.requested: list[tuple[str, frozenset[tuple[str, str]]]] = []

    def route(self, path: str, fixture: str, status: int = 200, root: bool = False, **query) -> None:
        """Serve a recorded body at a problem-set path (or, with `root`, at a path under the API root)."""
        self.route_body(path, (FIXTURES / fixture).read_bytes(), status, root, **query)

    def route_body(self, path: str, body: bytes, status: int = 200, root: bool = False, **query) -> None:
        prefix = "" if root else f"/problem-sets/{PROBLEM_SET_ID}"
        self.routes[(f"{prefix}{path}", _query_key(query))] = (status, body)

    @staticmethod
    def load(fixture: str) -> dict:
        """A recorded body as a dict, to route again with the few fields a test changes."""
        return json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))

    def route_json(self, path: str, payload: dict, status: int = 200, root: bool = False, **query) -> None:
        self.route_body(path, json.dumps(payload).encode(), status, root, **query)

    def get(self, url: str, params=None, timeout=None) -> requests.Response:
        key = (url.removeprefix(PTAClient.API_ROOT), _query_key(params or {}))
        self.requested.append(key)
        status, body = self.routes[key]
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
    config.xcpcio.problem_id = config.xcpcio.problem_id[:2]
    config.xcpcio.balloon_color = config.xcpcio.balloon_color[:2]
    return config


@pytest.fixture
def pta(monkeypatch) -> FakePTA:
    fake = FakePTA()
    monkeypatch.setattr(requests.Session, "get", lambda session, url, **kwargs: fake.get(url, **kwargs))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return fake
