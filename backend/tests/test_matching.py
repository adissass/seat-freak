import math
import random
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from backend.sync.matching import (
    RULES,
    EventCandidate,
    MatchRules,
    VenueCandidate,
    best_event_match,
    best_venue_match,
    conflicting_qualifiers,
    distance_km,
    name_similarity,
    performer_key,
)

T0 = datetime(2026, 11, 20, 0, 30, tzinfo=UTC)
NY_MIDNIGHT = datetime(2026, 11, 28, tzinfo=ZoneInfo("America/New_York"))


def ev(id_: int, name: str, venue_id: int = 1, delta: timedelta = timedelta()) -> EventCandidate:
    return EventCandidate(id_, name, venue_id, T0 + delta)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("The New River Ramblers", "New River Ramblers"),
        ("Bisons vs Rails", "Roanoke Rails at Blacksburg Bisons"),
        ("Hollow Pines: Acoustic Tour", "Hollow Pines"),
        ("Beyoncé", "Beyonce"),
    ],
)
def test_matching_event_names(a, b):
    probe = ev(0, a)
    assert best_event_match(probe, [ev(7, b, delta=timedelta(minutes=30))]) == 7


@pytest.mark.parametrize(
    ("probe", "candidate", "reason"),
    [
        (ev(0, "Bisons vs Rails"), ev(1, "Bisons vs Sentinels"), "different opponent"),
        (ev(0, "Midnight Holler"), ev(1, "Hollow Pines"), "different act"),
        (ev(0, "Midnight Holler"), ev(1, "Midnight Holler", delta=timedelta(hours=2, minutes=1)), "outside time window"),
        (ev(0, "Midnight Holler"), ev(1, "Midnight Holler", venue_id=2), "different venue"),
    ],
)
def test_non_matching_events(probe, candidate, reason):
    assert best_event_match(probe, [candidate]) is None, reason


def test_event_match_prefers_highest_score_then_closest_start_then_lowest_id():
    probe = ev(0, "Midnight Holler")
    candidates = [
        ev(5, "Midnight Holler with Hollow Pines"),
        ev(4, "Midnight Holler", delta=timedelta(minutes=90)),
        ev(3, "Midnight Holler", delta=timedelta(minutes=-15)),
        ev(2, "Midnight Holler", delta=timedelta(minutes=15)),
    ]
    assert best_event_match(probe, candidates) == 2
    assert best_event_match(probe, list(reversed(candidates))) == 2


def test_rules_are_tunable():
    strict = MatchRules(event_name_threshold=0.95, event_start_window=timedelta(minutes=10))
    probe = ev(0, "Hollow Pines: Acoustic Tour")
    assert best_event_match(probe, [ev(1, "Hollow Pines")]) == 1
    assert best_event_match(probe, [ev(1, "Hollow Pines")], strict) is None
    assert best_event_match(ev(0, "Hollow Pines"), [ev(1, "Hollow Pines", delta=timedelta(minutes=30))], strict) is None


def venue(id_, name, city="Blacksburg", state="VA", lat=37.2224, lon=-80.4196):
    return VenueCandidate(id_, name, city, state,
                          Decimal(str(lat)) if lat is not None else None,
                          Decimal(str(lon)) if lon is not None else None)


def test_venue_matches_nearby_with_similar_name():
    probe = venue(0, "Cassell Coliseum - Virginia Tech", lat=37.2226, lon=-80.4190)
    assert best_venue_match(probe, [venue(9, "Cassell Coliseum")]) == 9


def test_venue_name_only_match_requires_high_similarity_without_coordinates():
    assert best_venue_match(venue(0, "Cassell Coliseum", lat=None, lon=None), [venue(1, "Cassell Coliseum")]) == 1
    assert best_venue_match(venue(0, "Cassell Coliseum Annex", lat=None, lon=None), [venue(1, "Cassell Coliseum")]) is None


@pytest.mark.parametrize(
    ("probe", "reason"),
    [
        (venue(0, "Cassell Coliseum Virginia Tech", lat=37.2700, lon=-80.4196), "similar name more than 0.5 km away"),
        (venue(0, "Cassell Coliseum", lat=37.3200, lon=-80.4196), "same name more than 10 km away"),
        (venue(0, "Lane Stadium"), "different name at same spot"),
        (venue(0, "Cassell Coliseum", city="Roanoke"), "different city"),
        (venue(0, "Cassell Coliseum", state="NC"), "different state"),
    ],
)
def test_non_matching_venues(probe, reason):
    assert best_venue_match(probe, [venue(1, "Cassell Coliseum")]) is None, reason


def test_similarity_and_performer_keys_are_deterministic():
    assert name_similarity("A B C", "C B A") == 1.0
    assert name_similarity("", "") == 1.0
    assert performer_key("The Midnight Holler") == performer_key("midnight holler")


class TestBoundaries:
    def test_start_window_is_inclusive(self):
        probe = ev(0, "Midnight Holler")
        assert best_event_match(probe, [ev(1, "Midnight Holler", delta=timedelta(hours=2))]) == 1
        assert best_event_match(probe, [ev(1, "Midnight Holler", delta=-timedelta(hours=2))]) == 1
        assert best_event_match(probe, [ev(1, "Midnight Holler", delta=timedelta(hours=2, microseconds=1))]) is None

    def test_similarity_threshold_is_inclusive(self):
        a, b = "Hollow Pines Acoustic Tour", "Hollow Pines"
        score = name_similarity(a, b)
        assert score == 0.75
        assert best_event_match(ev(0, a), [ev(1, b)], MatchRules(event_name_threshold=score)) == 1
        assert best_event_match(ev(0, a), [ev(1, b)], MatchRules(event_name_threshold=math.nextafter(score, 1))) is None

    def test_venue_distance_limit_is_inclusive(self):
        a, b = venue(0, "Cassell Coliseum Virginia Tech"), venue(1, "Cassell Coliseum", lat=37.2260)
        km = distance_km(37.2224, -80.4196, 37.2260, -80.4196)
        assert best_venue_match(a, [b], MatchRules(venue_max_distance_km=km)) == 1
        assert best_venue_match(a, [b], MatchRules(venue_max_distance_km=math.nextafter(km, 0))) is None


class TestUnicodeAndOddInput:
    @pytest.mark.parametrize(("a", "b"), [
        ("東京事変 Live", "東京事変"),
        ("Кино: концерт", "кино концерт"),
        ("Sigur Rós", "SIGUR ROS"),
        ("Straße Fest", "STRASSE fest"),
    ])
    def test_non_latin_and_accented_names_match(self, a, b):
        assert name_similarity(a, b) >= RULES.event_name_threshold

    def test_names_without_word_characters_fall_back_to_exact_comparison(self):
        assert name_similarity("🎸🎸", "🎸🎸") == 1.0
        assert name_similarity("🎸🎸", "🥁") == 0.0
        assert name_similarity("", "Hollow Pines") == 0.0
        assert name_similarity("The", "the ") == 1.0

    def test_very_long_names_are_handled_quickly(self):
        long_a = " ".join(f"word{i}" for i in range(20_000))
        long_b = long_a + " encore"
        started = time.perf_counter()
        assert name_similarity(long_a, long_b) > 0.99
        assert time.perf_counter() - started < 1

    def test_accented_city_names_match(self):
        assert best_venue_match(venue(0, "Centre Bell", city="Montréal", state="QC"),
                                [venue(4, "Centre Bell", city="MONTREAL", state="qc")]) == 4


class TestManyNearDuplicates:
    def candidates(self) -> list[EventCandidate]:
        rng = random.Random(4604)
        names = ["Midnight Holler", "Midnight Holler Live", "Midnight Hollow", "Holler at Midnight", "Midnight Choir"]
        return [
            ev(i, rng.choice(names), venue_id=rng.choice([1, 2]), delta=timedelta(minutes=rng.randint(-240, 240)))
            for i in range(1, 2001)
        ]

    def test_result_is_independent_of_candidate_order(self):
        cands = self.candidates()
        expected = best_event_match(ev(0, "Midnight Holler"), cands)
        assert expected is not None
        for seed in range(5):
            shuffled = cands[:]
            random.Random(seed).shuffle(shuffled)
            assert best_event_match(ev(0, "Midnight Holler"), shuffled) == expected

    def test_winner_is_exact_name_at_same_venue_closest_in_time(self):
        cands = self.candidates()
        winner = next(c for c in cands if c.id == best_event_match(ev(0, "Midnight Holler"), cands))
        same = [c for c in cands if c.venue_id == 1 and name_similarity(c.name, "Midnight Holler") == 1.0
                and abs(c.starts_at - T0) <= timedelta(hours=2)]
        best_gap = min(abs(c.starts_at - T0) for c in same)
        assert winner.venue_id == 1 and name_similarity(winner.name, "Midnight Holler") == 1.0
        assert abs(winner.starts_at - T0) == best_gap
        assert winner.id == min(c.id for c in same if abs(c.starts_at - T0) == best_gap)

    def test_venue_ties_break_to_lowest_id(self):
        cands = [venue(i, "Cassell Coliseum") for i in (9, 3, 7)]
        assert best_venue_match(venue(0, "Cassell Coliseum"), cands) == 3



class TestTimeTBA:
    def tba(self, id_, name="Hokies vs Cavaliers", days=0):
        return EventCandidate(id_, name, 1, NY_MIDNIGHT + timedelta(days=days), time_tba=True)

    def timed(self, id_, hour, minute=0, name="Hokies vs Cavaliers", days=0):
        return EventCandidate(id_, name, 1, NY_MIDNIGHT + timedelta(days=days, hours=hour, minutes=minute))

    @pytest.mark.parametrize(("hour", "minute", "days", "matches"), [
        (0, 0, 0, True), (12, 0, 0, True), (23, 59, 0, True), (0, 0, 1, False), (23, 0, -1, False),
    ])
    def test_tba_covers_its_local_day(self, hour, minute, days, matches):
        timed = self.timed(2, hour, minute, days=days)
        assert (best_event_match(self.tba(0), [timed]) == 2) is matches
        assert (best_event_match(timed, [self.tba(1)]) == 1) is matches

    def test_two_tba_events_match_only_on_the_same_date(self):
        assert best_event_match(self.tba(0), [self.tba(1)]) == 1
        assert best_event_match(self.tba(0), [self.tba(1, days=1)]) is None

    def test_tba_still_requires_a_similar_name(self):
        assert best_event_match(self.tba(0), [self.timed(2, 19, name="Hokies vs Hurricanes")]) is None



class TestExactNameVenues:
    """Sources geocode the same venue differently (Ticketmaster puts Lane Stadium ~4 km north of it)."""

    @pytest.mark.parametrize(("name", "lat", "lon", "matches"), [
        ("Lane Stadium", 37.2556, -80.4290, True),
        ("lane stadium", 37.2556, -80.4290, True),
        ("The Lane Stadium", 37.2556, -80.4290, True),
        ("Lane Stadium", 37.3100, -80.4180, False),
        ("Lane Stadium Club", 37.2556, -80.4290, False),
    ])
    def test_exact_names_tolerate_bad_geocoding(self, name, lat, lon, matches):
        seeded = venue(1, "Lane Stadium", lat=37.2199, lon=-80.4180)
        assert (best_venue_match(venue(0, name, lat=lat, lon=lon), [seeded]) == 1) is matches

    def test_exact_name_limit_is_tunable_and_city_still_required(self):
        far = venue(0, "Lane Stadium", lat=37.2556, lon=-80.4290)
        seeded = venue(1, "Lane Stadium", lat=37.2199, lon=-80.4180)
        assert best_venue_match(far, [seeded], MatchRules(venue_exact_name_max_distance_km=1.0)) is None
        assert best_venue_match(venue(0, "Lane Stadium", city="Roanoke"), [seeded]) is None


@pytest.mark.parametrize(("a", "b", "conflict"), [
    ("Comedy Night: Early Show", "Comedy Night: Late Show", True),
    ("Hamlet (Matinee)", "Hamlet - Evening Performance", True),
    ("Comedy Night: Early Show", "Comedy Night - early show", False),
    ("Comedy Night: Early Show", "Comedy Night", False),
    ("Star City Comedy Late Night", "Star City Comedy Late Night", False),
    ("Bisons vs Rails", "Rails at Bisons", False),
])
def test_conflicting_performance_qualifiers(a, b, conflict):
    assert conflicting_qualifiers(a, b) is conflict


def test_early_and_late_shows_within_the_window_stay_separate():
    early = ev(1, "Comedy Night: Early Show")
    assert best_event_match(ev(0, "Comedy Night: Late Show", delta=timedelta(hours=2)), [early]) is None
    assert best_event_match(ev(0, "Comedy Night", delta=timedelta(hours=2)), [early]) == 1
