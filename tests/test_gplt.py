from adapter.gplt import adapter as gplt_adapter
from adapter.gplt.adapter import GPLTAdapter

P1, P2, P3 = "1100000000000000001", "1100000000000000002", "1100000000000000003"


def test_rankings_rank_by_position_across_pages(config, pta, monkeypatch):
    monkeypatch.setattr(gplt_adapter, "RANKINGS_PAGE_LIMIT", 2)
    pta.route("", "gplt/problem_set.json")
    pta.route("/common-rankings", "gplt/common_rankings_page0.json", page=0, limit=2)
    pta.route("/common-rankings", "gplt/common_rankings_page1.json", page=1, limit=2)

    rankings = GPLTAdapter(config).get_rankings()

    # Page 1 opens with PTA's tie-group rank 2; the board needs the overall position 3.
    assert [ranking.model_dump() for ranking in rankings] == [
        {"id": "542600000001", "rank": 1, "score": 60, "problems_score": {P1: 5, P2: 25, P3: 30}},
        {"id": "542600000002", "rank": 2, "score": 25, "problems_score": {P1: 0, P2: 25}},
        {"id": "542600000003", "rank": 3, "score": 25, "problems_score": {P2: 25}},
        {"id": "542600000004", "rank": 4, "score": 0, "problems_score": {}},
    ]


def test_contest_labels_unlabeled_problems_like_pta(config, pta):
    pta.route("", "gplt/problem_set.json")
    pta.route("/problem-types", "gplt/problem_types.json")

    contest = GPLTAdapter(config).get_contest()

    assert contest.title == "新生程序设计班级天梯赛——热身赛"
    assert [problem.model_dump() for problem in contest.problems] == [
        {"id": P1, "label": "L1-1", "score": 5},
        {"id": P2, "label": "7-2", "score": 25},
        {"id": P3, "label": "7-3", "score": 30},
    ]
