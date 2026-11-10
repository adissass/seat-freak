import logging
import threading
import time
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class SourceNotConfigured(RuntimeError):
    pass


class SourceError(RuntimeError):
    pass


class RateLimiter:
    def __init__(
        self,
        per_second: float,
        daily_limit: int | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.interval = 1.0 / per_second
        self.daily_limit = daily_limit
        self._clock = clock
        self._sleep = sleep
        self._next_at = 0.0
        self._day = date.today()
        self._count = 0
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day, self._count = today, 0
            if self.daily_limit is not None and self._count >= self.daily_limit:
                raise SourceError(f"daily request limit of {self.daily_limit} reached")
            now = self._clock()
            wait = self._next_at - now
            if wait > 0:
                self._sleep(wait)
                now += wait
            self._next_at = now + self.interval
            self._count += 1


class BaseClient:
    source_code: str
    base_url: str
    per_second: float = 5.0
    daily_limit: int | None = None
    max_retries: int = 4
    backoff_base: float = 0.5
    backoff_cap: float = 30.0
    timeout: float = 15.0

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._sleep = sleep
        self.limiter = RateLimiter(self.per_second, self.daily_limit, clock=clock, sleep=sleep)
        self.http = httpx.Client(base_url=self.base_url, transport=transport, timeout=self.timeout)

    @property
    def configured(self) -> bool:
        raise NotImplementedError

    def auth_params(self) -> dict[str, str]:
        return {}

    def headers(self) -> dict[str, str]:
        return {}

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not self.configured:
            raise SourceNotConfigured(f"{self.source_code} credentials are not set")
        query = {**(params or {}), **self.auth_params()}
        attempt = 0
        while True:
            attempt += 1
            retries_left = attempt <= self.max_retries
            self.limiter.acquire()
            try:
                response = self.http.get(path, params=query, headers=self.headers())
            except httpx.TransportError as exc:
                if not retries_left:
                    raise SourceError(f"{self.source_code}: {exc} (after {attempt} attempts)") from exc
                self._sleep(self._backoff(attempt - 1, None))
                continue
            if response.status_code in RETRY_STATUSES and retries_left:
                delay = self._backoff(attempt - 1, response.headers.get("Retry-After"))
                log.warning("%s returned %s; retrying in %.1fs", self.source_code, response.status_code, delay)
                self._sleep(delay)
                continue
            return self._decode(path, response, attempt)

    def _decode(self, path: str, response: httpx.Response, attempt: int) -> dict[str, Any] | None:
        if response.status_code == 204:
            return None
        if response.is_error:
            raise SourceError(f"{self.source_code}: HTTP {response.status_code} for {path} (after {attempt} attempts)")
        try:
            body = response.json()
        except ValueError as exc:
            raise SourceError(f"{self.source_code}: invalid JSON from {path}") from exc
        if not isinstance(body, dict):
            raise SourceError(f"{self.source_code}: expected a JSON object from {path}")
        return body

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), self.backoff_cap)
            except ValueError:
                pass
        return min(self.backoff_base * 2**attempt, self.backoff_cap)

    def close(self) -> None:
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()


PARSE_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError)


def parse_each[T](source: str, items: Any, parser: Callable[[Any], T | None]) -> list[T]:
    """Parse each raw record, skipping (and logging) malformed ones instead of failing the whole batch."""
    if not isinstance(items, Iterable) or isinstance(items, str | bytes | dict):
        log.warning("%s: expected a list of records, got %s", source, type(items).__name__)
        return []
    parsed: list[T] = []
    for raw in items:
        try:
            result = parser(raw)
        except PARSE_ERRORS as exc:
            log.warning("%s: skipping malformed record: %r", source, exc)
            continue
        if result is not None:
            parsed.append(result)
    return parsed


def to_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def to_price(value: Any) -> Decimal | None:
    number = to_decimal(value)
    return number if number is not None and number.is_finite() and number >= 0 else None


def to_coord(value: Any) -> Decimal | None:
    number = to_decimal(value)
    return number.quantize(Decimal("0.000001")) if number is not None else None


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None
