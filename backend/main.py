from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import admin, alerts, auth, booking, booking_admin, cheapest, events, movies, orders, watchlist
from backend.config import checked_jwt_secret, get_settings


def create_app() -> FastAPI:
    checked_jwt_secret(get_settings().jwt_secret)
    app = FastAPI(
        title="Seat Freak API",
        description="Find, compare and track cheap tickets for live events and movies.",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (auth, events, movies, cheapest, watchlist, alerts, orders, booking, booking_admin, admin):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
