from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.clients.base import BaseClient, parse_each, parse_utc, to_coord, to_price
from backend.clients.types import Area, EventData, PerformerData, PriceData, VenueData

STATUS_MAP = {
    "onsale": ("scheduled", "onsale"),
    "offsale": ("scheduled", "offsale"),
    "cancelled": ("cancelled", "cancelled"),
    "canceled": ("cancelled", "cancelled"),
    "postponed": ("postponed", "unknown"),
    "rescheduled": ("rescheduled", "onsale"),
}
UNDEFINED = {"", "undefined", "other"}


class TicketmasterClient(BaseClient):
    source_code = "ticketmaster"
    base_url = "https://app.ticketmaster.com/discovery/v2/"
    per_second = 4.5
    daily_limit = 5000
    page_size = 100
    max_pages = 5

    def __init__(self, api_key: str, **kwargs):
        self.api_key = api_key
        super().__init__(**kwargs)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def auth_params(self) -> dict[str, str]:
        return {"apikey": self.api_key}

    def fetch_events(self, area: Area, start: datetime, end: datetime) -> list[EventData]:
        params: dict[str, Any] = {
            "startDateTime": _tm_time(start),
            "endDateTime": _tm_time(end),
            "sort": "date,asc",
            "size": self.page_size,
        }
        if area.has_coordinates:
            params.update(latlong=f"{area.latitude},{area.longitude}", radius=area.radius_miles, unit="miles")
        else:
            params["city"] = area.city
            if area.state:
                params["stateCode"] = area.state

        events: list[EventData] = []
        for page in range(self.max_pages):
            body = self.get_json("events.json", {**params, "page": page}) or {}
            events.extend(parse_each(self.source_code, (body.get("_embedded") or {}).get("events") or [], parse_event))
            info = body.get("page", {})
            if page + 1 >= info.get("totalPages", 0):
                break
        return events


def _tm_time(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean(name: str | None) -> str | None:
    return None if name is None or name.strip().lower() in UNDEFINED else name.strip()


def _start(dates: dict[str, Any]) -> tuple[datetime | None, bool]:
    """Start time and whether only the date is known (time TBA: stored at local midnight)."""
    start = dates.get("start", {})
    if start.get("dateTime"):
        return parse_utc(start["dateTime"]), False
    if not start.get("localDate") or start.get("dateTBA") or start.get("dateTBD"):
        return None, False
    try:
        tz = ZoneInfo(dates.get("timezone") or "America/New_York")
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("America/New_York")
    if start.get("localTime"):
        return datetime.fromisoformat(f"{start['localDate']}T{start['localTime']}").replace(tzinfo=tz), False
    return datetime.fromisoformat(start["localDate"]).replace(tzinfo=tz), True


def parse_venue(raw: dict[str, Any]) -> VenueData:
    location = raw.get("location") or {}
    return VenueData(
        external_id=raw["id"],
        name=raw.get("name") or "Unknown venue",
        address=(raw.get("address") or {}).get("line1"),
        city=(raw.get("city") or {}).get("name") or "",
        state=(raw.get("state") or {}).get("stateCode"),
        postal_code=raw.get("postalCode"),
        country=(raw.get("country") or {}).get("countryCode") or "US",
        latitude=to_coord(location.get("latitude")),
        longitude=to_coord(location.get("longitude")),
        url=raw.get("url"),
    )


def parse_price(ranges: list[dict[str, Any]]) -> PriceData | None:
    priced = [r for r in ranges if isinstance(r, dict) and to_price(r.get("min")) is not None]
    if not priced:
        return None
    best = min(priced, key=lambda r: to_price(r["min"]))
    low = to_price(best["min"])
    high = to_price(best.get("max"))
    return PriceData(min_price=low, max_price=high if high is not None and high >= low else None,
                     currency=best.get("currency") or "USD")


def parse_event(raw: dict[str, Any]) -> EventData | None:
    venues = raw.get("_embedded", {}).get("venues") or []
    starts_at, time_tba = _start(raw.get("dates", {}))
    if not venues or starts_at is None:
        return None
    status, sale_status = STATUS_MAP.get(raw.get("dates", {}).get("status", {}).get("code", ""), ("scheduled", "unknown"))
    classification = (raw.get("classifications") or [{}])[0]
    images = sorted(raw.get("images") or [], key=lambda i: i.get("width") or 0, reverse=True)
    performers = [
        PerformerData(
            external_id=a["id"],
            name=a.get("name") or "Unknown",
            performer_type=_clean(((a.get("classifications") or [{}])[0].get("segment") or {}).get("name")),
            image_url=next((i.get("url") for i in a.get("images") or []), None),
            url=a.get("url"),
        )
        for a in raw.get("_embedded", {}).get("attractions") or []
        if a.get("id")
    ]
    return EventData(
        source="ticketmaster",
        external_id=raw["id"],
        name=raw.get("name") or "Untitled event",
        starts_at=starts_at,
        venue=parse_venue(venues[0]),
        url=raw.get("url"),
        timezone=raw.get("dates", {}).get("timezone"),
        time_tba=time_tba,
        status=status,
        sale_status=sale_status,
        category=_clean((classification.get("segment") or {}).get("name")),
        subcategory=_clean((classification.get("genre") or {}).get("name")),
        image_url=images[0].get("url") if images else None,
        performers=performers,
        price=parse_price(raw.get("priceRanges") or []),
    )
