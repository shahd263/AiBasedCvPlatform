"""FastAPI application entry point."""

from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from api.routes.auth import router as auth_router
from api.routes.resume import router as resume_router
from api.routes.template import router as template_router
from api.routes.aiBased import router as aiBased_router
from api.routes.JobScraping import router as JobScraping_router
from api.routes.analysis import router as analysis_router
from api.routes.autofill import router as autofill_router
from api.routes.applications import router as applications_router
from Core.lifespan import lifespan



app = FastAPI(title="AI-based CV Platform", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   
    allow_methods=["*"],   
    allow_headers=["*"],   
)

app.include_router(auth_router, prefix="/api")
app.include_router(resume_router, prefix="/api")
app.include_router(template_router, prefix="/api")
app.include_router(aiBased_router, prefix="/api")
app.include_router(JobScraping_router, prefix="/api")
app.include_router(analysis_router, prefix="/api")
app.include_router(autofill_router, prefix="/api")
app.include_router(applications_router, prefix="/api")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
