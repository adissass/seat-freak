from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.clients.base import BaseClient, parse_each, parse_utc, to_coord, to_price
from backend.clients.types import Area, EventData, PerformerData, PriceData, VenueData

CATEGORY_MAP = {
    "concert": "Music",
    "concerts": "Music",
    "music_festival": "Music",
    "sports": "Sports",
    "theater": "Arts & Theatre",
    "broadway_tickets_national": "Arts & Theatre",
    "comedy": "Arts & Theatre",
    "family": "Family",
}
STATUS_MAP = {"cancelled": "cancelled", "canceled": "cancelled", "postponed": "postponed", "rescheduled": "rescheduled"}


class SeatGeekClient(BaseClient):
    source_code = "seatgeek"
    base_url = "https://api.seatgeek.com/2/"
    per_second = 2.0
    page_size = 100
    max_pages = 5

    def __init__(self, client_id: str, client_secret: str = "", **kwargs):
        self.client_id = client_id
        self.client_secret = client_secret
        super().__init__(**kwargs)

    @property
    def configured(self) -> bool:
        return bool(self.client_id)

    def auth_params(self) -> dict[str, str]:
        params = {"client_id": self.client_id}
        if self.client_secret:
            params["client_secret"] = self.client_secret
        return params

    def fetch_events(self, area: Area, start: datetime, end: datetime) -> list[EventData]:
        params: dict[str, Any] = {
            "datetime_utc.gte": start.strftime("%Y-%m-%dT%H:%M:%S"),
            "datetime_utc.lte": end.strftime("%Y-%m-%dT%H:%M:%S"),
            "sort": "datetime_utc.asc",
            "per_page": self.page_size,
        }
        if area.has_coordinates:
            params.update(lat=area.latitude, lon=area.longitude, range=f"{area.radius_miles}mi")
        else:
            params["venue.city"] = area.city
            if area.state:
                params["venue.state"] = area.state

        events: list[EventData] = []
        for page in range(1, self.max_pages + 1):
            body = self.get_json("events", {**params, "page": page}) or {}
            batch = body.get("events") or []
            events.extend(parse_each(self.source_code, batch, parse_event))
            meta = body.get("meta") or {}
            if not batch or page * meta.get("per_page", self.page_size) >= meta.get("total", 0):
                break
        return events


def _title(slug: str | None) -> str | None:
    return slug.replace("_", " ").title() if slug else None


def parse_venue(raw: dict[str, Any]) -> VenueData:
    location = raw.get("location") or {}
    return VenueData(
        external_id=str(raw["id"]),
        name=raw.get("name") or "Unknown venue",
        address=raw.get("address"),
        city=raw.get("city") or "",
        state=raw.get("state"),
        postal_code=raw.get("postal_code"),
        country=raw.get("country") or "US",
        latitude=to_coord(location.get("lat")),
        longitude=to_coord(location.get("lon")),
        capacity=raw.get("capacity") or None,
        url=raw.get("url"),
    )


def _local_midnight(local: str, timezone: str | None) -> datetime:
    try:
        tz = ZoneInfo(timezone or "America/New_York")
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("America/New_York")
    return datetime.combine(date.fromisoformat(local[:10]), datetime.min.time(), tzinfo=tz)


def parse_event(raw: dict[str, Any]) -> EventData | None:
    venue = raw.get("venue")
    if not venue or raw.get("date_tbd"):
        return None
    time_tba = bool(raw.get("time_tbd")) and bool(raw.get("datetime_local"))
    starts_at = _local_midnight(raw["datetime_local"], venue.get("timezone")) if time_tba else parse_utc(raw.get("datetime_utc"))
    if starts_at is None:
        return None
    stats = raw.get("stats") or {}
    low, high = to_price(stats.get("lowest_price")), to_price(stats.get("highest_price"))
    price = PriceData(low, high if high is not None and high >= low else None) if low is not None else None
    taxonomies = raw.get("taxonomies") or []
    root = next((t for t in taxonomies if not t.get("parent_id")), taxonomies[0] if taxonomies else {})
    category = CATEGORY_MAP.get(root.get("name", ""), _title(root.get("name")))
    performers = [
        PerformerData(
            external_id=str(p["id"]),
            name=p.get("name") or "Unknown",
            performer_type=_title(p.get("type")),
            image_url=p.get("image"),
            url=p.get("url"),
        )
        for p in sorted(raw.get("performers") or [], key=lambda p: not p.get("primary"))
        if p.get("id") is not None
    ]
    status = STATUS_MAP.get((raw.get("status") or "").lower(), "scheduled")
    sale_status = "cancelled" if status == "cancelled" else ("onsale" if stats.get("listing_count") else "unknown")
    return EventData(
        source="seatgeek",
        external_id=str(raw["id"]),
        name=raw.get("title") or raw.get("short_title") or "Untitled event",
        starts_at=starts_at,
        venue=parse_venue(venue),
        url=raw.get("url"),
        timezone=venue.get("timezone"),
        time_tba=time_tba,
        status=status,
        sale_status=sale_status,
        category=category,
        subcategory=_title(raw.get("type")),
        image_url=next((p.image_url for p in performers if p.image_url), None),
        performers=performers,
        price=price,
    )
