from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.api.deps import DB
from backend.api.movies import Day, Latitude, Longitude, Radius, ZipCode, day_range, location
from backend.models import Event, Movie
from backend.schemas.catalog import CheapestEventOut, CheapestMovieOut
from backend.schemas.common import PathId
from backend.services.queries import current_prices_for_event, find_showtimes

router = APIRouter(prefix="/cheapest", tags=["cheapest"])


@router.get("/events/{event_id}", response_model=CheapestEventOut)
def cheapest_for_event(event_id: PathId, db: DB) -> CheapestEventOut:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    prices = current_prices_for_event(db, event_id)
    return CheapestEventOut(event_id=event.id, event_name=event.name, cheapest=prices[0] if prices else None, by_source=prices)


@router.get("/movies/{movie_id}", response_model=CheapestMovieOut)
def cheapest_for_movie(
    movie_id: PathId,
    db: DB,
    lat: Latitude = None,
    lon: Longitude = None,
    zip: ZipCode = None,
    radius_miles: Radius = 25,
    day: Day = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> CheapestMovieOut:
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(404, "Movie not found")
    start, end = day_range(day, 1 if day else 7)
    options = find_showtimes(
        db, movie_id=movie_id, origin=location(db, lat, lon, zip), radius_miles=radius_miles,
        start=start, end=end, sort="price", limit=limit, priced_only=True,
    )
    return CheapestMovieOut(movie_id=movie.id, movie_title=movie.title, cheapest=options[0] if options else None, options=options)
