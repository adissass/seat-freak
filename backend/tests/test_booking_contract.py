import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from backend.booking_contract import OPERATIONS, build_contract, export_contract
from backend.config import ROOT
from backend.main import app
from backend.schemas import booking as b


@pytest.mark.parametrize("payload", [
    {"kind": "assigned", "event_id": 1, "ticket_ids": [2, 3]},
    {"kind": "ga", "event_id": 1, "section_id": 2, "quantity": 3},
    {"kind": "resale", "resale_id": 2},
])
def test_hold_request_has_one_explicit_selection_kind(payload):
    assert b.HoldRequest.model_validate(payload).model_dump() == payload


@pytest.mark.parametrize("payload", [
    {"kind": "assigned", "event_id": 1, "ticket_ids": []},
    {"kind": "assigned", "event_id": 1, "ticket_ids": [2, 2]},
    {"kind": "assigned", "event_id": 1, "ticket_ids": [0]},
    {"kind": "assigned", "event_id": 1, "ticket_ids": [True]},
    {"kind": "assigned", "event_id": 1, "ticket_ids": [2], "quantity": 1},
    {"kind": "ga", "event_id": 1, "section_id": 2, "quantity": 0},
    {"kind": "ga", "event_id": 1, "section_id": 2, "quantity": True},
    {"kind": "ga", "event_id": 1, "section_id": 2, "quantity": 101},
    {"kind": "ga", "event_id": 1, "section_id": 2, "quantity": 1, "ticket_ids": [2]},
    {"kind": "resale", "resale_id": 2**63},
    {"kind": "primary", "event_id": 1},
])
def test_hold_request_rejects_ambiguous_or_invalid_selections(payload):
    with pytest.raises(ValidationError):
        b.HoldRequest.model_validate(payload)


@pytest.mark.parametrize("value", ["-0.01", "0", "12.501", "100000000", "NaN", "Infinity"])
def test_resale_price_has_database_precision_and_positive_finite_value(value):
    with pytest.raises(ValidationError):
        b.ResalePriceIn(price=value)


def test_money_remains_decimal_and_serializes_as_a_string():
    price = b.ResalePriceIn(price="12.50")
    assert price.price == Decimal("12.50")
    assert price.model_dump(mode="json") == {"price": "12.50"}
    assert b.ConfirmBookingIn(hold_ids=[1, 2]).payment_method == "simulated"
    with pytest.raises(ValidationError):
        b.ConfirmBookingIn(hold_ids=[1], payment_method="stripe_test")
    with pytest.raises(ValidationError):
        b.ConfirmBookingIn(hold_ids=[1, 1])


def test_report_totals_can_exceed_the_single_order_column_limit():
    report = b.ReportRow(event_id=1, completed_primary_orders=20, completed_resale_orders=0,
                         primary_amount="1000000000.00", resale_amount="0.00")
    assert report.model_dump(mode="json")["primary_amount"] == "1000000000.00"


@pytest.mark.parametrize("key", ["", "has space", "x\n", "x" * 129, "é"])
def test_confirmation_key_is_bounded_nonspace_ascii(key):
    with pytest.raises(ValidationError):
        TypeAdapter(b.IdempotencyKey).validate_python(key)


def test_valid_key_and_admin_event_require_aware_time_and_known_timezone():
    assert TypeAdapter(b.IdempotencyKey).validate_python("booking-123") == "booking-123"
    fields = dict(name="Show", venue_id=1, starts_at=datetime.now(UTC), timezone="America/New_York",
                  event_type="concert", max_tickets_per_user=4, resale_enabled=False)
    assert b.BookingEventIn(**fields).timezone == "America/New_York"
    for bad in ({"starts_at": datetime(2027, 1, 1)}, {"timezone": "Mars/Here"}, {"timezone": ""},
                {"max_tickets_per_user": 0}):
        with pytest.raises(ValidationError):
            b.BookingEventIn(**(fields | bad))


def test_openapi_artifact_matches_typed_contract_and_all_references_resolve(tmp_path):
    schema = build_contract()
    target = tmp_path / "booking.json"
    export_contract(target)
    assert json.loads(target.read_text()) == schema
    assert json.loads((ROOT / "docs/booking-openapi.json").read_text()) == schema
    ids = []
    for method, path, request, _response, status, access in OPERATIONS:
        op = schema["paths"][path][method]
        ids.append(op["operationId"])
        assert op["x-implementation-status"] == "planned"
        assert op["security"] == ([] if access == "public" else [{"BearerAuth": []}])
        assert ("requestBody" in op) == (request is not None)
        assert str(status) in op["responses"]
    assert len(ids) == len(set(ids))

    def walk(value):
        if isinstance(value, dict):
            if "$ref" in value:
                assert value["$ref"].startswith("#/components/schemas/")
                assert value["$ref"].split("/")[-1] in schema["components"]["schemas"]
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(schema)
    confirmation = schema["paths"]["/booking/orders"]["post"]
    assert {"200", "201", "401", "409", "422"} <= set(confirmation["responses"])
    assert confirmation["parameters"][0]["name"] == "Idempotency-Key"
    assert confirmation["parameters"][0]["required"]
    assert schema["components"]["schemas"]["BookingOrderOut"]["properties"]["total_amount"]["type"] == "string"


def test_live_booking_routes_mount_primary_and_resale_operations():
    paths = app.openapi()["paths"]
    assert "/api/booking/holds" in paths
    assert "/api/booking/orders" in paths
    assert "/api/booking/tickets" in paths
    assert "/api/booking/resales" in paths and "/api/booking/resales/mine" in paths
    assert "/api/admin/booking/reports" in paths and "/api/admin/booking/events/{event_id}/publish" in paths
