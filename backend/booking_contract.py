"""Generate the planned OpenAPI handoff; nothing here mounts live API routes."""

import json
import re
from pathlib import Path

from pydantic import TypeAdapter
from pydantic.json_schema import models_json_schema

from backend.schemas import booking as b
from backend.schemas.common import DbId, Page

# method, path, request model, response model, success status, access
OPERATIONS = (
    ("get", "/booking/events/{event_id}/inventory", None, b.InventoryOut, 200, "public"),
    ("post", "/booking/holds", b.HoldRequest, b.HoldsOut, 201, "user"),
    ("get", "/booking/holds", None, b.HoldsOut, 200, "user"),
    ("post", "/booking/holds/release", b.HoldIdsIn, b.HoldsOut, 200, "user"),
    ("post", "/booking/orders", b.ConfirmBookingIn, b.BookingOrderOut, 201, "user"),
    ("get", "/booking/orders", None, Page[b.BookingOrderOut], 200, "user"),
    ("get", "/booking/orders/{order_id}", None, b.BookingOrderOut, 200, "user"),
    ("post", "/booking/orders/{order_id}/cancel", None, b.BookingOrderOut, 200, "user"),
    ("get", "/booking/tickets", None, Page[b.OwnedTicketOut], 200, "user"),
    ("get", "/booking/tickets/{ticket_id}", None, b.OwnedTicketOut, 200, "user"),
    ("get", "/booking/resales", None, Page[b.ResaleOut], 200, "public"),
    ("get", "/booking/resales/mine", None, Page[b.ResaleOut], 200, "user"),
    ("get", "/booking/resales/{resale_id}", None, b.ResaleOut, 200, "public"),
    ("post", "/booking/resales", b.ResaleIn, b.ResaleOut, 201, "user"),
    ("patch", "/booking/resales/{resale_id}", b.ResalePriceIn, b.ResaleOut, 200, "user"),
    ("post", "/booking/resales/{resale_id}/cancel", None, b.ResaleOut, 200, "user"),
    ("get", "/admin/booking/venues", None, Page[b.VenueOut], 200, "admin"),
    ("post", "/admin/booking/venues", b.VenueIn, b.VenueOut, 201, "admin"),
    ("patch", "/admin/booking/venues/{venue_id}", b.VenueIn, b.VenueOut, 200, "admin"),
    ("get", "/admin/booking/venues/{venue_id}/sections", None, Page[b.SectionOut], 200, "admin"),
    ("post", "/admin/booking/venues/{venue_id}/sections", b.SectionIn, b.SectionOut, 201, "admin"),
    ("patch", "/admin/booking/sections/{section_id}", b.SectionIn, b.SectionOut, 200, "admin"),
    ("get", "/admin/booking/sections/{section_id}/seats", None, Page[b.SeatOut], 200, "admin"),
    ("post", "/admin/booking/sections/{section_id}/seats", b.SeatIn, b.SeatOut, 201, "admin"),
    ("patch", "/admin/booking/seats/{seat_id}", b.SeatIn, b.SeatOut, 200, "admin"),
    ("post", "/admin/booking/events", b.BookingEventIn, b.BookingEventOut, 201, "admin"),
    ("get", "/admin/booking/events", None, Page[b.BookingEventOut], 200, "admin"),
    ("get", "/admin/booking/events/{event_id}", None, b.BookingEventOut, 200, "admin"),
    ("patch", "/admin/booking/events/{event_id}", b.BookingEventIn, b.BookingEventOut, 200, "admin"),
    ("put", "/admin/booking/events/{event_id}/sections", b.EventSectionIn, b.EventSectionIn, 200, "admin"),
    ("get", "/admin/booking/events/{event_id}/sections", None, Page[b.EventSectionIn], 200, "admin"),
    ("post", "/admin/booking/events/{event_id}/publish", None, b.BookingEventOut, 200, "admin"),
    ("put", "/admin/booking/theaters/{theater_id}/venue", b.TheaterLinkIn, b.TheaterLinkIn, 200, "admin"),
    ("put", "/admin/booking/showtimes/{showtime_id}/event", b.ScreeningLinkIn, b.ScreeningLinkIn, 200, "admin"),
    ("get", "/admin/booking/screenings", None, Page[b.AdminScreeningOut], 200, "admin"),
    ("get", "/admin/booking/reports", None, Page[b.ReportRow], 200, "admin"),
)


def build_contract() -> dict:
    models = {(b.BookingErrorOut, "serialization")}
    for _, _, request, response, _, _ in OPERATIONS:
        if request is not None:
            models.add((request, "validation"))
        models.add((response, "serialization"))
    refs, definitions = models_json_schema(
        sorted(models, key=lambda pair: (pair[0].__name__, pair[1])),
        ref_template="#/components/schemas/{model}",
    )
    paths = {}
    for method, path, request, response, status, access in OPERATIONS:
        success = {"description": "Recorded server result", "content": {
            "application/json": {"schema": refs[response, "serialization"]},
        }}
        responses = {str(status): success, "404": {"description": "Unknown or non-owned resource"},
                     "422": {"description": "FastAPI request validation error (detail is a list of field errors)"}}
        parameters = [{"name": name, "in": "path", "required": True, "schema": TypeAdapter(DbId).json_schema()}
                      for name in re.findall(r"{(\w+)}", path)]
        if method == "get" and response.__name__.startswith("Page["):
            parameters.extend([
                {"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}},
                {"name": "offset", "in": "query", "schema": {
                    "type": "integer", "minimum": 0, "maximum": 1000000, "default": 0,
                }},
            ])
        if path == "/booking/holds" and method == "get":
            parameters.append({"name": "hold_ids", "in": "query", "required": True, "style": "form", "explode": True,
                               "schema": {"type": "array", "minItems": 1, "maxItems": 100, "uniqueItems": True,
                                          "items": TypeAdapter(DbId).json_schema()}})
        if path == "/booking/orders" and method == "post":
            parameters.append({"name": "Idempotency-Key", "in": "header", "required": True,
                               "schema": TypeAdapter(b.IdempotencyKey).json_schema()})
            responses["200"] = success | {"description": "Idempotent replay of recorded result"}
            responses["201"]["description"] = "New persisted result, including a recorded failed simulated payment"
        if path == "/booking/resales" and method == "get":
            parameters.append({"name": "event_id", "in": "query", "schema": TypeAdapter(DbId).json_schema()})
        if path == "/admin/booking/reports":
            parameters.extend({"name": name, "in": "query", "required": True,
                               "schema": {"type": "string", "format": "date-time"}} for name in ("start", "end"))
        if method != "get":
            responses["409"] = {"description": "Recoverable booking conflict; use detail.code", "content": {
                "application/json": {"schema": refs[b.BookingErrorOut, "serialization"]},
            }}
        operation = {
            "operationId": method + "_" + re.sub(r"[^a-z0-9]+", "_", path).strip("_"),
            "summary": method.upper() + " " + path,
            "x-implementation-status": "planned",
            "x-access": access,
            "parameters": parameters,
            "responses": responses,
            "security": [] if access == "public" else [{"BearerAuth": []}],
        }
        if request is not None:
            operation["requestBody"] = {"required": True, "content": {
                "application/json": {"schema": refs[request, "validation"]},
            }}
        if access != "public":
            responses["401"] = {"description": "Missing or expired authentication"}
            responses["403"] = {"description": "Forbidden action; admin routes require is_admin"}
        paths.setdefault(path, {})[method] = operation
    return {
        "openapi": "3.1.0",
        "info": {"title": "Seat Freak booking contract (planned)", "version": "0.1.0",
                 "description": "Issue #45 handoff. These routes are NOT mounted in the live app. "
                                "Implementation belongs to #47/#48/#49. Local USD inventory; simulated payments only."},
        "servers": [{"url": "/api"}],
        "paths": paths,
        "components": {"schemas": definitions["$defs"], "securitySchemes": {
            "BearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
        }},
    }


def export_contract(path: Path) -> None:
    path.write_text(json.dumps(build_contract(), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":  # pragma: no cover
    export_contract(Path(__file__).resolve().parents[1] / "docs" / "booking-openapi.json")
