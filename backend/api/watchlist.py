from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.api.deps import DB, CurrentUser
from backend.models import Event, Movie, SavedItem
from backend.schemas.activity import SavedItemOut, TargetIn
from backend.schemas.catalog import MovieSummary
from backend.schemas.common import PathId
from backend.services.queries import event_summaries

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


def require_target(db: Session, body: TargetIn) -> None:
    model, target_id = (Event, body.event_id) if body.event_id is not None else (Movie, body.movie_id)
    if db.get(model, target_id) is None:
        raise HTTPException(404, f"{model.__name__} not found")


def get_owned[T](db: Session, model: type[T], item_id: int, user_id: int) -> T:
    item = db.get(model, item_id)
    if item is None or item.user_id != user_id:
        raise HTTPException(404, "Not found")
    return item


def _out(db: Session, items: list[SavedItem]) -> list[SavedItemOut]:
    events = event_summaries(db, [i.event_id for i in items if i.event_id])
    return [
        SavedItemOut(id=i.id, item_type="event", created_at=i.created_at, event=events[i.event_id])
        if i.event_id
        else SavedItemOut(id=i.id, item_type="movie", created_at=i.created_at, movie=MovieSummary.build(i.movie))
        for i in items
    ]


def _load(db: Session, *where) -> list[SavedItem]:
    return list(db.scalars(
        select(SavedItem)
        .where(*where)
        .options(selectinload(SavedItem.movie).selectinload(Movie.genres))
        .order_by(SavedItem.created_at.desc(), SavedItem.id.desc())
    ))


@router.get("", response_model=list[SavedItemOut])
def list_saved(user: CurrentUser, db: DB) -> list[SavedItemOut]:
    return _out(db, _load(db, SavedItem.user_id == user.id))


@router.post("", response_model=SavedItemOut, status_code=status.HTTP_201_CREATED)
def save_item(body: TargetIn, user: CurrentUser, db: DB) -> SavedItemOut:
    require_target(db, body)
    item = SavedItem(user_id=user.id, event_id=body.event_id, movie_id=body.movie_id)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Already in your watchlist") from None
    return _out(db, _load(db, SavedItem.id == item.id))[0]


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_saved(item_id: PathId, user: CurrentUser, db: DB) -> Response:
    db.delete(get_owned(db, SavedItem, item_id, user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
