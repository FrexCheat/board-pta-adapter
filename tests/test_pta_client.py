import pytest

from adapter.pta.client import PTAClient, PTAClientError


def test_http_errors_surface_as_pta_client_error(config, pta):
    # PTA answers common-rankings on an ACM problem set with HTTP 400 PROBLEM_SET_SERVICE_INVALID_PROBLEM_SET_TYPE.
    pta.route("", "xcpc/problem_set.json")
    pta.route("/common-rankings", "xcpc/common_rankings_invalid_type.json", status=400, page=0, limit=100)
    client = PTAClient(pta_session="session", problem_set_id=config.pta.problem_set_id)

    with pytest.raises(PTAClientError):
        client.fetch_common_rankings(0, 100)
