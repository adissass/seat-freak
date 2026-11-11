from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.api.deps import DB, CurrentUser
from backend.api.watchlist import get_owned, require_target
from backend.models import PriceAlert
from backend.schemas.activity import AlertIn, AlertOut
from backend.schemas.common import PathId
from backend.services.alerts import evaluate_alerts
from backend.services.queries import price_out

router = APIRouter(prefix="/alerts", tags=["price alerts"])


def _query():
    return select(PriceAlert).options(
        selectinload(PriceAlert.event), selectinload(PriceAlert.movie), selectinload(PriceAlert.triggered_listing)
    )


def _out(alert: PriceAlert) -> AlertOut:
    return AlertOut(
        id=alert.id, event_id=alert.event_id, movie_id=alert.movie_id,
        item_name=alert.event.name if alert.event else alert.movie.title,
        target_price=alert.target_price, currency=alert.currency, is_active=alert.is_active,
        triggered_at=alert.triggered_at,
        triggered_price=price_out(alert.triggered_listing) if alert.triggered_listing else None,
        created_at=alert.created_at,
    )


def _reload(db: Session, alert_id: int) -> AlertOut:
    return _out(db.scalar(_query().where(PriceAlert.id == alert_id).execution_options(populate_existing=True)))


@router.get("", response_model=list[AlertOut])
def list_alerts(user: CurrentUser, db: DB, triggered: bool | None = None) -> list[AlertOut]:
    query = _query().where(PriceAlert.user_id == user.id).order_by(
        PriceAlert.triggered_at.desc().nulls_last(), PriceAlert.created_at.desc(), PriceAlert.id.desc()
    )
    if triggered is not None:
        query = query.where(PriceAlert.triggered_at.is_not(None) if triggered else PriceAlert.triggered_at.is_(None))
    return [_out(a) for a in db.scalars(query)]


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def create_alert(body: AlertIn, user: CurrentUser, db: DB) -> AlertOut:
    require_target(db, body)
    alert = PriceAlert(user_id=user.id, event_id=body.event_id, movie_id=body.movie_id,
                       target_price=body.target_price, currency=body.currency)
    db.add(alert)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have an alert for this item") from None
    evaluate_alerts(db, [alert.id])
    db.commit()
    return _reload(db, alert.id)


def _arm(db: Session, alert: PriceAlert) -> AlertOut:
    alert.is_active = True
    db.flush()
    evaluate_alerts(db, [alert.id])
    db.commit()
    return _reload(db, alert.id)


@router.post("/{alert_id}/reset", response_model=AlertOut)
def reset_alert(alert_id: PathId, user: CurrentUser, db: DB) -> AlertOut:
    alert = get_owned(db, PriceAlert, alert_id, user.id)
    alert.triggered_at = None
    alert.triggered_listing_id = None
    return _arm(db, alert)


@router.post("/{alert_id}/pause", response_model=AlertOut)
def pause_alert(alert_id: PathId, user: CurrentUser, db: DB) -> AlertOut:
    alert = get_owned(db, PriceAlert, alert_id, user.id)
    alert.is_active = False
    db.commit()
    return _reload(db, alert.id)


@router.post("/{alert_id}/resume", response_model=AlertOut)
def resume_alert(alert_id: PathId, user: CurrentUser, db: DB) -> AlertOut:
    return _arm(db, get_owned(db, PriceAlert, alert_id, user.id))


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(alert_id: PathId, user: CurrentUser, db: DB) -> Response:
    db.delete(get_owned(db, PriceAlert, alert_id, user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
