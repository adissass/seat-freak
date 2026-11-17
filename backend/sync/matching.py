"""Deterministic cross-source matching rules for venues, events and performers."""

import math
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from functools import lru_cache

from backend.models.events import tba_day_end


@dataclass(frozen=True)
class MatchRules:
    event_start_window: timedelta = timedelta(hours=2)
    event_name_threshold: float = 0.6
    venue_max_distance_km: float = 0.5
    venue_name_threshold_near: float = 0.5
    venue_name_threshold_no_coords: float = 0.85
    venue_exact_name_max_distance_km: float = 10.0


RULES = MatchRules()

STOPWORDS = frozenset({"the", "a", "an", "and", "at", "vs", "v", "versus", "with", "feat", "ft", "featuring", "presents"})
EXCLUSIVE_QUALIFIERS = (frozenset({"early", "late"}), frozenset({"matinee", "evening"}))


@dataclass(frozen=True)
class VenueCandidate:
    id: int
    name: str
    city: str
    state: str | None
    latitude: Decimal | float | None
    longitude: Decimal | float | None


@dataclass(frozen=True)
class EventCandidate:
    id: int
    name: str
    venue_id: int
    starts_at: datetime
    time_tba: bool = False
    timezone: str | None = None


@lru_cache(maxsize=8192)
def tokens(text: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return frozenset(t for t in re.findall(r"[^\W_]+", stripped) if t not in STOPWORDS)


def normalize(text: str) -> str:
    return " ".join(sorted(tokens(text)))


def name_similarity(a: str, b: str) -> float:
    """Mean of overlap coefficient and Jaccard index over case-folded, accent-stripped word tokens."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 1.0 if a.strip().lower() == b.strip().lower() else 0.0
    shared = len(ta & tb)
    return (shared / min(len(ta), len(tb)) + shared / len(ta | tb)) / 2


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def venue_match_score(a: VenueCandidate, b: VenueCandidate, rules: MatchRules = RULES) -> float | None:
    if normalize(a.city) != normalize(b.city):
        return None
    if a.state and b.state and a.state.strip().upper() != b.state.strip().upper():
        return None
    score = name_similarity(a.name, b.name)
    coords = (a.latitude, a.longitude, b.latitude, b.longitude)
    if all(c is not None for c in coords):
        km = distance_km(*(float(c) for c in coords))
        if km <= rules.venue_max_distance_km and score >= rules.venue_name_threshold_near:
            return score
        exact = normalize(a.name) == normalize(b.name)
        return score if exact and km <= rules.venue_exact_name_max_distance_km else None
    return score if score >= rules.venue_name_threshold_no_coords else None


def best_venue_match(venue: VenueCandidate, candidates: Iterable[VenueCandidate], rules: MatchRules = RULES) -> int | None:
    scored = [(s, -c.id) for c in candidates if (s := venue_match_score(venue, c, rules)) is not None]
    return -max(scored)[1] if scored else None


def same_slot(a: EventCandidate, b: EventCandidate, rules: MatchRules = RULES) -> bool:
    """Start times within the window; a time-TBA event (local midnight) covers its whole day."""
    if a.time_tba and b.time_tba:
        return a.starts_at == b.starts_at
    if a.time_tba or b.time_tba:
        day, timed = (a, b) if a.time_tba else (b, a)
        return day.starts_at <= timed.starts_at < tba_day_end(day.starts_at, day.timezone)
    return abs(a.starts_at - b.starts_at) <= rules.event_start_window


def conflicting_qualifiers(a: str, b: str) -> bool:
    """Both names mark a performance and the marks differ, e.g. "Early Show" vs "Late Show"."""
    ta, tb = tokens(a), tokens(b)
    return any(ta & group and tb & group and ta & group != tb & group for group in EXCLUSIVE_QUALIFIERS)


def event_match_score(event: EventCandidate, other: EventCandidate, rules: MatchRules = RULES) -> float | None:
    if event.venue_id != other.venue_id or not same_slot(event, other, rules):
        return None
    if conflicting_qualifiers(event.name, other.name):
        return None
    score = name_similarity(event.name, other.name)
    return score if score >= rules.event_name_threshold else None


def best_event_match(event: EventCandidate, candidates: Iterable[EventCandidate], rules: MatchRules = RULES) -> int | None:
    scored = [
        (s, -abs(event.starts_at - c.starts_at), -c.id)
        for c in candidates
        if (s := event_match_score(event, c, rules)) is not None
    ]
    return -max(scored)[2] if scored else None


def performer_key(name: str) -> str:
    return normalize(name)
