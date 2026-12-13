import time

import numpy as np
from pydantic import TypeAdapter

from adapter.models.config import Config
from adapter.models.gplt import Contest, Problem, Ranking, Student, Team
from adapter.pta_client import PTAClient
from adapter.utils import SheetReader

# PTA serves at most 100 common-rankings entries per page, whatever `limit` asks for.
RANKINGS_PAGE_LIMIT = 100


class GPLTAdapter:
    def __init__(self, config: Config):
        self.config = config
        self.sheet = SheetReader(config.gplt.excel_path, config.gplt.sheet_name)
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
        source = self.sheet.load()
        df = source.iloc[:, [0, 1, 2, 3, 5, 6]].copy()
        df.columns = ["id", "team_id", "name", "school", "college", "class"]
        df["id"] = df["id"].astype(str).str.strip()
        df["team_id"] = df["team_id"].astype(str).str.strip()
        df["name"] = df["name"].astype(str).str.strip()

        student_list_adapter = TypeAdapter(list[Student])
        data = df.replace({np.nan: None}).to_dict(orient="records")
        return student_list_adapter.validate_python(data)

    def get_teams(self) -> list[Team]:
        source = self.sheet.load()
        df = source.iloc[:, [1, 4, 3, 5, 6]].copy()
        df.columns = ["id", "name", "school", "college", "class"]
        df["id"] = df["id"].astype(str).str.strip()
        df = df.drop_duplicates(subset=["id"], keep="first")
        data = df.replace({np.nan: None}).to_dict(orient="records")

        team_list_adapter = TypeAdapter(list[Team])
        return team_list_adapter.validate_python(data)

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
