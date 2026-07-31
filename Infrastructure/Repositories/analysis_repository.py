"""Analysis repository implementation using SQLAlchemy (async)."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from Entites.Analysis import Analysis
from Infrastructure.Database.models.analysis_model import AnalysisModel


class AnalysisRepository:
    """SQLAlchemy async implementation for Analysis persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    def _to_domain(self, model: AnalysisModel) -> Analysis:
        return Analysis(
            id=model.id,
            user_id=model.user_id,
            filename=model.filename,
            score=model.score,
            analysis_json=model.analysis_json,
            created_at=model.created_at,
        )

    async def create(
        self,
        user_id: int,
        analysis_json: dict | None = None,
        filename: str | None = None,
        score: int | None = None,
    ) -> Analysis:
        model = AnalysisModel(user_id=user_id, analysis_json=analysis_json)
        if filename is not None:
            model.filename = filename
        if score is not None:
            model.score = score
        self._db.add(model)
        await self._db.commit()
        await self._db.refresh(model)
        return self._to_domain(model)

    async def get_by_id(self, analysis_id: int) -> Analysis | None:
        result = await self._db.execute(select(AnalysisModel).where(AnalysisModel.id == analysis_id))
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def get_all_by_user_id(self, user_id: int) -> list[Analysis]:
        result = await self._db.execute(
            select(AnalysisModel)
            .where(AnalysisModel.user_id == user_id)
            .order_by(AnalysisModel.created_at.desc(), AnalysisModel.id.desc())
        )
        models = result.scalars().all()
        return [self._to_domain(m) for m in models]

    async def delete(self, analysis_id: int) -> bool:
        result = await self._db.execute(select(AnalysisModel).where(AnalysisModel.id == analysis_id))
        model = result.scalar_one_or_none()
        if not model:
            return False
        await self._db.delete(model)
        await self._db.commit()
        return True
