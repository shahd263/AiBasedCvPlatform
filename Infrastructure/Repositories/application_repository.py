"""Application repository implementation using SQLAlchemy (async)."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from Entites.Application import Application
from Infrastructure.Database.models.application_model import ApplicationModel


class ApplicationRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    def _to_domain(self, model: ApplicationModel) -> Application:
        return Application(
            id=model.id,
            user_id=model.user_id,
            resume_id=model.resume_id,
            job_url=model.job_url,
            status=model.status,
            fields_succeeded=model.fields_succeeded,
            fields_failed=model.fields_failed,
            fields_skipped=model.fields_skipped,
            pages_filled=model.pages_filled,
            applied_at=model.applied_at,
        )

    async def create(
        self,
        user_id: int,
        resume_id: int,
        job_url: str,
        status: str,
        fields_succeeded: int,
        fields_failed: int,
        fields_skipped: int,
        pages_filled: int,
    ) -> Application:
        model = ApplicationModel(
            user_id=user_id,
            resume_id=resume_id,
            job_url=job_url,
            status=status,
            fields_succeeded=fields_succeeded,
            fields_failed=fields_failed,
            fields_skipped=fields_skipped,
            pages_filled=pages_filled,
            applied_at=datetime.utcnow(),
        )
        self._db.add(model)
        await self._db.commit()
        await self._db.refresh(model)
        return self._to_domain(model)

    async def get_all_by_user(self, user_id: int) -> list[Application]:
        result = await self._db.execute(
            select(ApplicationModel)
            .where(ApplicationModel.user_id == user_id)
            .order_by(ApplicationModel.applied_at.desc())
        )
        return [self._to_domain(m) for m in result.scalars().all()]
