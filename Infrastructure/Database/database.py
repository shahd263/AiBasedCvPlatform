"""Database connection and session management (async)."""
from collections.abc import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from Core.config import settings
from Infrastructure.Database.base import Base
from Infrastructure.Database.models import (  # noqa: F401 - register models
    UserModel,
    ResumeModel,
    TemplateModel,
    AnalysisModel,
    ApplicationModel,
)

# Async engine and session for the application
async_engine = create_async_engine(
    settings.get_async_database_url(),
    pool_pre_ping=True,
    echo=False,
)
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)

# Sync engine (optional, for migrations or scripts)
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


async def create_tables() -> None:
    """Create all database tables. Call on application startup."""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# ---------------------------------------------------------------------------
# Seed data — templates that must exist in every environment
# ---------------------------------------------------------------------------
_TEMPLATE_SEEDS = [
    {
        "id": 1,
        "template_path": "cv_template1.html",
        "picture_path": "Templates/pics/cv_template1.jpg",
        "description": "Modern Professional",
    },
]


async def seed_templates() -> None:
    """Insert default templates if the table is empty."""
    from sqlalchemy import select, insert
    from Infrastructure.Database.models.template_model import TemplateModel

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(TemplateModel).limit(1))
        if result.scalar_one_or_none() is not None:
            return  # already seeded

        await session.execute(insert(TemplateModel).values(_TEMPLATE_SEEDS))
        await session.commit()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that yields an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
