from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.webapp.api import router as api_router
from app.webapp.ws import router as ws_router

STATIC_DIR = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Qo'qon — Toshkent Taksi Bot WebApp")
    app.include_router(api_router)
    app.include_router(ws_router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
