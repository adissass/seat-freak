"""Issue #22: retrying a checkout with the same Idempotency-Key returns the original order."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.api import orders as orders_api
from backend.models import Order, TicketListing
from backend.tests import factories
from backend.tests.api.conftest import auth


def current_listing(db, event) -> TicketListing:
    return db.scalars(select(TicketListing).where(TicketListing.event_id == event.id, TicketListing.source_code == "seed")
                      .order_by(TicketListing.fetched_at.desc())).first()


def order(client, headers, listing_id: int, quantity: int = 1, key: str | bytes | None = None):
    extra = {"Idempotency-Key": key} if key is not None else {}
    return client.post("/api/orders", headers=headers | extra, json={"listing_id": listing_id, "quantity": quantity})


def orders_in_db(db) -> int:
    return db.scalar(select(func.count(Order.id)))


def test_retry_with_the_same_key_returns_the_original_order(client, db, headers, catalog):
    listing = current_listing(db, catalog["concert"])
    first = order(client, headers, listing.id, 2, key="checkout-1")
    again = order(client, headers, listing.id, 2, key="checkout-1")
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert orders_in_db(db) == 1


def test_replay_wins_over_later_listing_and_order_changes(client, db, headers, catalog):
    concert = catalog["concert"]
    listing = current_listing(db, concert)
    created = order(client, headers, listing.id, key="k").json()
    factories.listing(db, concert, "seed", "10.00")
    client.post(f"/api/orders/{created['id']}/cancel", headers=headers)
    replay = order(client, headers, listing.id, key="k")
    assert replay.status_code == 200
    assert (replay.json()["id"], replay.json()["status"], replay.json()["unit_price"]) == (created["id"], "cancelled", 32.5)
    assert orders_in_db(db) == 1


@pytest.mark.parametrize("change", ["quantity", "listing"])
def test_same_key_with_different_details_is_a_conflict(client, db, headers, catalog, change):
    listing = current_listing(db, catalog["concert"])
    other = current_listing(db, catalog["game"])
    order(client, headers, listing.id, 1, key="k")
    retry = order(client, headers, other.id if change == "listing" else listing.id, 3 if change == "quantity" else 1, key="k")
    assert retry.status_code == 409
    assert retry.json() == {"detail": "Idempotency key reused with different order details"}
    assert orders_in_db(db) == 1


def test_keys_are_scoped_to_the_signed_in_user(client, db, headers, catalog):
    listing = current_listing(db, catalog["concert"])
    stranger = auth(factories.user(db, "stranger@example.com"))
    mine = order(client, headers, listing.id, 2, key="shared")
    theirs = order(client, stranger, listing.id, 5, key="shared")
    assert (mine.status_code, theirs.status_code) == (201, 201)
    assert mine.json()["id"] != theirs.json()["id"] and theirs.json()["quantity"] == 5
    assert client.get("/api/orders", headers=stranger).json()[0]["id"] == theirs.json()["id"]


def test_new_keys_and_missing_keys_create_separate_orders(client, db, headers, catalog):
    listing = current_listing(db, catalog["concert"])
    statuses = [order(client, headers, listing.id, key=k).status_code for k in ("a", "b", None, None)]
    assert statuses == [201, 201, 201, 201]
    assert orders_in_db(db) == 4


@pytest.mark.parametrize("key", ["", "x" * 129, "tab\tkey", "bad\nkey", "bad\x7fkey", "café".encode()])
def test_malformed_keys_are_rejected(client, db, headers, catalog, key):
    listing = current_listing(db, catalog["concert"])
    assert order(client, headers, listing.id, key=key).status_code == 422
    assert orders_in_db(db) == 0


@pytest.mark.parametrize("key", ["k", "x" * 128, "550e8400-e29b-41d4-a716-446655440000", "~ !\"#$%"])
def test_printable_ascii_keys_up_to_128_characters_are_accepted(client, db, headers, catalog, key):
    listing = current_listing(db, catalog["concert"])
    assert order(client, headers, listing.id, key=key).status_code == 201


def test_a_failed_request_does_not_claim_the_key(client, db, headers, catalog):
    stale = db.scalars(select(TicketListing).where(TicketListing.event_id == catalog["concert"].id)
                       .order_by(TicketListing.fetched_at)).first()
    assert order(client, headers, stale.id, key="k").status_code == 404
    assert order(client, headers, current_listing(db, catalog["concert"]).id, key="k").status_code == 201


def test_a_duplicate_caught_by_the_unique_index_is_replayed(client, db, headers, catalog, monkeypatch):
    listing = current_listing(db, catalog["concert"])
    first = order(client, headers, listing.id, key="k").json()
    real_replay, calls = orders_api._replay, []

    def miss_first_lookup(*args):
        calls.append(args)
        return None if len(calls) == 1 else real_replay(*args)

    monkeypatch.setattr(orders_api, "_replay", miss_first_lookup)
    raced = order(client, headers, listing.id, key="k")
    assert (raced.status_code, raced.json()["id"], len(calls)) == (200, first["id"], 2)
    assert orders_in_db(db) == 1


def test_unrelated_integrity_failures_are_not_mistaken_for_a_replay(client, db, headers, catalog, monkeypatch):
    listing = current_listing(db, catalog["concert"])
    assert order(client, headers, listing.id, key="first").status_code == 201

    def fail_commit():
        raise IntegrityError("INSERT INTO orders", {}, RuntimeError("unrelated constraint failure"))

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(IntegrityError, match="unrelated constraint failure"):
        order(client, headers, listing.id, key="second")


def post(client, headers, listing_id, key="purchase-1", quantity=2):
    return client.post("/api/orders", headers={**headers, "Idempotency-Key": key},
                       json={"listing_id": listing_id, "quantity": quantity})


def test_equivalent_normalized_request_replays(client, headers, db, catalog):
    listing = current_listing(db, catalog["concert"])
    first = post(client, headers, listing.id)
    replay = client.post("/api/orders", headers={**headers, "Idempotency-Key": "purchase-1"},
                         json={"listing_id": str(listing.id), "quantity": "2"})
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]


@pytest.mark.parametrize("change", ["new_price", "cancelled_event", "started_event", "cancelled_order"])
def test_successful_replay_survives_catalog_and_order_changes(client, headers, db, catalog, now, change):
    listing = current_listing(db, catalog["concert"])
    first = post(client, headers, listing.id).json()
    if change == "new_price":
        factories.listing(db, catalog["concert"], "seed", "99.00", now + timedelta(seconds=1))
    elif change == "cancelled_event":
        catalog["concert"].status = "cancelled"
    elif change == "started_event":
        catalog["concert"].starts_at = now - timedelta(days=1)
    else:
        assert client.post(f"/api/orders/{first['id']}/cancel", headers=headers).status_code == 200
    db.flush()
    response = post(client, headers, listing.id)
    assert response.status_code == 200
    assert response.json()["id"] == first["id"]
    assert response.json()["unit_price"] == first["unit_price"]
    assert response.json()["status"] == ("cancelled" if change == "cancelled_order" else "confirmed")
    assert db.scalar(select(func.count(Order.id))) == 1


def test_conflict_is_checked_before_revalidating_new_details(client, headers, db, catalog):
    listing = current_listing(db, catalog["concert"])
    assert post(client, headers, listing.id).status_code == 201
    assert post(client, headers, 999999).status_code == 409


def test_database_enforces_user_key_uniqueness(db, user, catalog):
    listing = current_listing(db, catalog["concert"])
    values = dict(user_id=user.id, listing_id=listing.id, quantity=1, unit_price=listing.min_price,
                  currency=listing.currency, idempotency_key="database-unique-key")
    db.add(Order(**values))
    db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(Order(**values))
        db.flush()
    assert db.scalar(select(func.count(Order.id))) == 1


def test_showtime_replay_and_new_intent(client, headers, db, catalog):
    listing = db.scalar(select(TicketListing).where(TicketListing.showtime_id == catalog["near_late"].id))
    first = post(client, headers, listing.id)
    assert first.status_code == 201
    assert post(client, headers, listing.id).json()["id"] == first.json()["id"]
    assert post(client, headers, listing.id, key="another-intent").status_code == 201
    assert db.scalar(select(func.count(Order.id))) == 2
