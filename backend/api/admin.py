from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import select

from backend.api.deps import DB, AdminUser
from backend.clients import build_clients
from backend.clients.types import Area
from backend.config import get_settings
from backend.db import SessionLocal
from backend.models import SyncRun
from backend.schemas.admin import SyncAccepted, SyncIn, SyncRunOut
from backend.sync.runner import resolve_area, sync_area

router = APIRouter(prefix="/admin", tags=["admin"])


def run_sync(area: Area, force: bool, events: bool, movies: bool) -> None:
    settings = get_settings()
    clients = build_clients(settings)
    try:
        sync_area(SessionLocal, clients, settings, area, force=force, include_events=events, include_movies=movies)
    finally:
        clients.close()


def get_sync_runner() -> Callable[[Area, bool, bool, bool], None]:
    return run_sync


SyncRunner = Annotated[Callable[[Area, bool, bool, bool], None], Depends(get_sync_runner)]


@router.post("/sync", response_model=SyncAccepted, status_code=status.HTTP_202_ACCEPTED)
def trigger_sync(body: SyncIn, _: AdminUser, background: BackgroundTasks, runner: SyncRunner) -> SyncAccepted:
    area = resolve_area(get_settings(), body.city, body.state, body.latitude, body.longitude, body.radius_miles)
    background.add_task(runner, area, body.force, body.events, body.movies)
    return SyncAccepted(status="accepted", area=area.label)


@router.get("/sync-runs", response_model=list[SyncRunOut])
def list_sync_runs(_: AdminUser, db: DB, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[SyncRun]:
    return list(db.scalars(select(SyncRun).order_by(SyncRun.started_at.desc(), SyncRun.id.desc()).limit(limit)))
