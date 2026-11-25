# Matching benchmark

`backend/tests/fixtures/matching_benchmark.json` is a labelled set of cross-source cases. For each case it lists:
- why the expected result is right;
- where the record shapes come from (provenance);
- which records must end up as the same event and the same venue.

`backend/tests/test_matching_benchmark.py` turns each record into a raw Ticketmaster Discovery or SeatGeek v2 payload. It runs that payload through the production path: the parsers (`parse_event`), the matching rules (`backend/sync/matching.py`) and the upsert (`sync_area`). It then compares the resulting rows with the labels, in both source orders and after a forced re-sync.

This is a small, reviewed benchmark, not an accuracy measurement. The counts below say how these 19 cases behave. They don't predict a precision or recall on live data.

## Provenance

- **Venues and coordinates** are real. Lane Stadium's Ticketmaster coordinates are the ones observed in the 2026-11-10 Blacksburg sync.
- **Event names** follow the patterns seen in that sync and in the existing client samples. They're fictional, except the Virginia Tech vs. Virginia naming.
- **Dates** are fixed in 2027, so the results don't depend on today.
- **No live payloads** are stored. Issue #23 covers sanitized samples from the providers.

## Results

| | Cases | Before (`main`) | After this change |
|---|---|---|---|
| Expected match | 11 | 11 merged | 11 merged |
| Expected non-match | 6 | **1 false merge** (E09) | 0 false merges |
| Ambiguous (reported, not scored) | 2 | kept separate | kept separate |
| Same result in both source orders and after a re-sync | 19 | 19 | 19 |

There were no missed matches. Every case keeps its per-source identities (`event_sources`, `venue_sources`), and the merged-status case (E06) keeps the cancellation.

### Confirmed error and fix

**E09, early and late shows.** "Comedy Night: Early Show" at 19:00 on one source and "Comedy Night: Late Show" at 21:00 on the other were merged. The names score 0.675 (threshold 0.6) and the start times are inside the 2-hour window. The fix is the smallest one that covers it: names carrying conflicting performance qualifiers (`early`/`late`, `matinee`/`evening`) never match. A name without a qualifier still matches either one, and no threshold changed. `test_matching.py` has the regressions.

## Case list

| Id | Expect | Case |
|---|---|---|
| V01 | match | Lane Stadium, identical names 4 km apart (Ticketmaster geocoding) |
| V02 | match | "Cassell Coliseum" vs "Cassell Coliseum - Virginia Tech" |
| V03 | non-match | Moss Arts Center vs The Lyric Theatre, 0.4 km apart |
| V04 | non-match | "Paramount Theater" in Charlottesville vs Bristol |
| V05 | match | Berglund Center, one side without coordinates |
| V06 | ambiguous | Berglund Center arena vs its Performing Arts Theatre, no coordinates |
| V07 | non-match | identical names in the same city 11 km apart (beyond the 10 km allowance) |
| E01 | match | team order reversed, 30 minutes apart |
| E02 | non-match | same venue and time, different opponent (separate events at one shared venue) |
| E03 | match | one source's matinee and evening stay apart; the other source's evening joins the evening |
| E04 | match | Ticketmaster date only (TBA) vs SeatGeek kickoff time |
| E05 | match | TBA on the 25-hour fall-back day, timed listing at 23:30 local |
| E06 | match | one source cancelled; still one event, status cancelled |
| E07 | match | headliner with support act vs headliner only |
| E08 | non-match | same act and venue on consecutive nights |
| E09 | non-match | early show vs late show, two hours apart |
| E10 | match | doubleheader: each game pairs with its own game |
| E11 | ambiguous | doors time (17:30) vs show time (20:00), 2.5 h apart |
| E12 | match | sponsor suffix on one source |

## Open decisions (not changed here)

- **V06, halls inside one complex.** Without coordinates, "Berglund Center" and "Berglund Center - Performing Arts Theatre" stay separate venues. That's probably correct, because they're different halls. If the team wants one venue per complex, it's a data-model decision (venue hierarchy), not a threshold change.
- **E11, doors vs. show time.** Identical names 2.5 hours apart at the same venue stay separate, because the window is 2 hours. Widening the window for identical names would merge this case. It would also merge genuine early and late performances that lack a qualifier, so it needs evidence from #23's live samples first.
