from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import settings


def create_app() -> FastAPI:
    application = FastAPI(title="PatchPilot · Autonomous GitHub Issue-to-PR Agent")
    application.mount("/static", StaticFiles(directory=settings.static_dir), name="static")
    application.include_router(router)
    return application


app = create_app()
