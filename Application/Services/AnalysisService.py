"""Analysis service: list by user, get by id, delete."""
from Entites.Analysis import Analysis
from Infrastructure.Repositories.analysis_repository import AnalysisRepository


class AnalysisNotFoundError(Exception):
    """Raised when an analysis is not found by id."""

    def __init__(self, analysis_id: int) -> None:
        self.analysis_id = analysis_id
        super().__init__(f"Analysis not found: id={analysis_id}")


class AnalysisService:
    """Handles analysis create, reads, and delete."""

    def __init__(self, analysis_repository: AnalysisRepository) -> None:
        self._repo = analysis_repository

    async def add_analysis(
        self,
        user_id: int,
        analysis_json: dict | None = None,
        filename: str | None = None,
        score: int | None = None,
    ) -> Analysis:
        """Persist a new analysis for the user. Filename and score use DB defaults when omitted."""
        return await self._repo.create(
            user_id=user_id,
            analysis_json=analysis_json,
            filename=filename,
            score=score,
        )

    async def get_all_by_user_id(self, user_id: int) -> list[Analysis]:
        """Return all analyses for the user."""
        return await self._repo.get_all_by_user_id(user_id)

    async def get_by_id(self, analysis_id: int) -> Analysis:
        """Return analysis by id. Raises AnalysisNotFoundError if not found."""
        analysis = await self._repo.get_by_id(analysis_id)
        if not analysis:
            raise AnalysisNotFoundError(analysis_id)
        return analysis

    async def delete(self, analysis_id: int) -> None:
        """Delete analysis by id. Raises AnalysisNotFoundError if not found."""
        deleted = await self._repo.delete(analysis_id)
        if not deleted:
            raise AnalysisNotFoundError(analysis_id)
