import time

from adapter.config import Config
from adapter.gplt.models import Contest, Problem, Ranking, Student, Team
from adapter.pta.client import PTAClient
from adapter.roster import read_gplt_roster

# PTA serves at most 100 common-rankings entries per page
RANKINGS_PAGE_LIMIT = 100


class GPLTAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.pta_client = PTAClient(
            pta_session=config.pta.pta_session,
            problem_set_id=config.pta.problem_set_id,
        )

    def get_contest(self) -> Contest:
        problem_set = self.pta_client.fetch_problem_set()
        problem_types = self.pta_client.fetch_problem_types()
        return Contest(
            title=problem_set.problemSet.name,
            standard_1=self.config.gplt.standard_1,
            standard_2=self.config.gplt.standard_2,
            problems=[Problem(id=p.id, label=p.display_label, score=p.score) for p in problem_types.labels],
        )

    def get_students(self) -> list[Student]:
        rows = read_gplt_roster(self.config.gplt.excel_path, self.config.gplt.sheet_name)
        return [
            Student.model_validate(
                {
                    "id": row.student_id,
                    "team_id": row.team_id,
                    "name": row.name,
                    "school": row.school,
                    "college": row.college,
                    "class": row.class_name,
                }
            )
            for row in rows
        ]

    def get_teams(self) -> list[Team]:
        rows = read_gplt_roster(self.config.gplt.excel_path, self.config.gplt.sheet_name)
        first_row_by_team_id = {}
        for row in rows:
            first_row_by_team_id.setdefault(row.team_id, row)
        return [
            Team.model_validate(
                {
                    "id": row.team_id,
                    "name": row.team_name,
                    "school": row.school,
                    "college": row.college,
                    "class": row.class_name,
                }
            )
            for row in first_row_by_team_id.values()
        ]

    def get_rankings(self) -> list[Ranking]:
        rankings: list[Ranking] = []
        page = 0
        while True:
            common_rankings = self.pta_client.fetch_common_rankings(page, RANKINGS_PAGE_LIMIT)
            for item in common_rankings.commonRankings:
                ranking = Ranking(
                    id=common_rankings.studentUserById[item.user.studentUserId].studentNumber,
                    # Positional rank: PTA's own `rank` restarts tie groups at page starts (…, 199, 200, 190, …).
                    rank=len(rankings) + 1,
                    score=item.totalScore,
                    problems_score=item.problemScoreByProblemSetProblemId,
                )
                rankings.append(ranking)
            page += 1
            if page * RANKINGS_PAGE_LIMIT >= common_rankings.total:
                return rankings
            time.sleep(1)
