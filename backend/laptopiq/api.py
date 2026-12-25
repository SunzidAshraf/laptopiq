"""The web API, which also serves the built chat page. Run: python -m laptopiq.api"""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints

from laptopiq import catalog
from laptopiq.chat import Assistant, ChatState, Reply
from laptopiq.llm import Service, Settings
from laptopiq.reading import Reader, understand
from laptopiq.recommend import PROFILES
from laptopiq.search.engine import SearchEngine
from laptopiq.search.filters import Filter
from laptopiq.search.query import BDT_PER_USD, Preference
from laptopiq.wording import Writer

log = logging.getLogger("laptopiq")
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAPTOPIQ_DATA", ROOT / "data" / "processed"))
PAGE = ROOT / "frontend" / "dist"
MAX_BODY = 20_000

Short = Annotated[str, StringConstraints(max_length=60)]
Label = Annotated[str, StringConstraints(max_length=200)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterIn(_Strict):
    field: Short
    op: Short
    value: FiniteFloat | Annotated[list[Short], Field(min_length=1, max_length=40)]
    label: Label = ""
    source: Label = ""


class PreferenceIn(_Strict):
    name: Short
    field: Short
    op: Literal["<=", ">="]
    value: FiniteFloat
    source: Label = ""


class StateIn(_Strict):
    """Sent back unchanged by the page. Checked again here, because anyone can edit it."""

    filters: list[FilterIn] = Field(default=[], max_length=20)
    preferences: list[PreferenceIn] = Field(default=[], max_length=10)
    text: str = Field(default="", max_length=200)
    use: Literal[tuple(PROFILES)] | None = None  # type: ignore[valid-type]
    by_price: bool = False
    ignore_price: bool = False
    taka: bool = False
    shown: list[int] = Field(default=[], max_length=10)
    seen: list[Label] = Field(default=[], max_length=200)
    focus: int | None = None

    def to_state(self) -> ChatState:
        filters = tuple(
            Filter(f.field, f.op, tuple(f.value) if isinstance(f.value, list) else f.value,
                   f.label, f.source) for f in self.filters)
        wishes = tuple(Preference(p.name, p.field, p.op, p.value, p.source)
                       for p in self.preferences)
        for wish in wishes:
            Filter(wish.field, wish.op, wish.value)  # refuses unknown columns
        return ChatState(filters, wishes, self.text, self.use, self.by_price, self.ignore_price,
                         self.taka, tuple(self.shown), tuple(self.seen), self.focus)


class ChatIn(_Strict):
    message: str = Field(default="", max_length=500)
    state: StateIn = StateIn()


class BrowseIn(_Strict):
    """The address of the browse page: every filter, the order and the page number."""

    q: str = Field(default="", max_length=100)
    brand: list[Short] = Field(default=[], max_length=40)
    cpu: list[Short] = Field(default=[], max_length=10)
    os: list[Short] = Field(default=[], max_length=10)
    panel: list[Short] = Field(default=[], max_length=10)
    graphics: Literal["dedicated", "integrated"] | None = None
    touch: bool | None = None
    reviewed: bool = False
    price_min: Annotated[FiniteFloat, Field(ge=0)] | None = None
    price_max: Annotated[FiniteFloat, Field(ge=0)] | None = None
    ram_min: Annotated[FiniteFloat, Field(ge=0)] | None = None
    storage_min: Annotated[FiniteFloat, Field(ge=0)] | None = None
    screen_min: Annotated[FiniteFloat, Field(ge=0)] | None = None
    screen_max: Annotated[FiniteFloat, Field(ge=0)] | None = None
    weight_max: Annotated[FiniteFloat, Field(ge=0)] | None = None
    currency: Literal["usd", "bdt"] = "usd"
    use: Literal[tuple(PROFILES)] = "general"  # type: ignore[valid-type]
    sort: Literal[catalog.SORTS] = "score"  # type: ignore[valid-type]
    page: int = Field(default=1, ge=1, le=10_000)

    def to_request(self) -> catalog.Request:
        filters = [Filter(name, "in", tuple(values)) for name, values in (
            ("brand", self.brand), ("cpu_maker", self.cpu), ("os", self.os),
            ("panel_type", self.panel)) if values]
        if self.graphics:
            filters.append(Filter("gpu_type", "in", (self.graphics,)))
        if self.touch is not None:
            filters.append(Filter("touchscreen", "=", int(self.touch)))
        rate = BDT_PER_USD if self.currency == "bdt" else 1
        # 1 TB drives are listed as 1000 or 1024 GB.
        storage = self.storage_min
        if storage and storage % 1024 == 0:
            storage = storage * 1000 / 1024
        for name, op, value in (
                ("price_usd", ">=", self.price_min and self.price_min / rate),
                ("price_usd", "<=", self.price_max and self.price_max / rate),
                ("ram_gb", ">=", self.ram_min), ("storage_gb", ">=", storage),
                ("screen_inches", ">=", self.screen_min), ("screen_inches", "<=", self.screen_max),
                ("weight_kg", "<=", self.weight_max)):
            if value is not None:
                filters.append(Filter(name, op, value))
        return catalog.Request(self.q, tuple(filters), self.reviewed, self.use, self.sort,
                               self.page, self.currency == "bdt")


class RateLimit:
    """At most `limit` requests a minute for each address. Kept in memory, for one process."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._times: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, who: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._times) > 10_000:
                self._times = defaultdict(deque, {
                    k: v for k, v in self._times.items() if v and now - v[-1] < 60})
            times = self._times[who]
            while times and now - times[0] >= 60:
                times.popleft()
            if len(times) >= self._limit:
                return False
            times.append(now)
            return True


def create_app(engine: SearchEngine | None = None, service: Service | None = None,
               per_minute: int = 60, page: Path = PAGE) -> FastAPI:
    parts: dict[str, Any] = {}

    @asynccontextmanager
    async def start(_: FastAPI) -> AsyncIterator[None]:
        ready = engine or SearchEngine.open(DATA)
        parts["assistant"] = Assistant(ready.con, ready)
        parts["catalog"] = catalog.Catalog(ready.con, parts["assistant"])
        ai = service or Service(Settings.from_env())
        parts["writer"], parts["reader"] = Writer(ai), Reader(ai)
        yield

    app = FastAPI(title="LaptopIQ", lifespan=start)
    limit = RateLimit(per_minute)
    reads = RateLimit(per_minute * 4)  # browsing asks more often, and never uses the AI
    # All requests share one database connection, and mixing them gives wrong answers. A search
    # takes about 20 ms, so they take turns. The slow AI steps happen outside the lock.
    turn = threading.Lock()

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]
                    ) -> Response:
        trace_id, begin = uuid.uuid4().hex[:12], time.perf_counter()
        if request.url.path.startswith("/api/"):
            who = request.client.host if request.client else "unknown"
            size = request.headers.get("content-length", "0")
            if request.method == "POST" and (not size.isdigit() or int(size) > MAX_BODY
                                             or "content-length" not in request.headers):
                return Response("Request too large", 413)
            allowed = limit if request.method == "POST" else reads
            if request.url.path != "/api/health" and not allowed.allow(who):
                return Response("Too many requests. Please wait a minute.", 429,
                                {"Retry-After": "60"})
        response = await call_next(request)
        response.headers.update({
            "X-Trace-Id": trace_id, "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        if not request.url.path.startswith(("/docs", "/openapi")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            # What was typed is not logged.
            log.info("%s %s %s %d %.0fms", trace_id, request.method, request.url.path,
                     response.status_code, (time.perf_counter() - begin) * 1000)
        return response

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "laptops": parts["assistant"].count,
                "meaning_search": parts["assistant"].meaning_on,
                "ai_reading": parts["reader"].on, "ai_wording": parts["writer"].on}

    @app.get("/api/profiles")
    def profiles() -> dict[str, Any]:
        return {name: {"label": p.label, "weights": p.weights} for name, p in PROFILES.items()}

    @app.get("/api/facets")
    def facets() -> dict[str, Any]:
        return parts["catalog"].facets

    @app.get("/api/laptops")
    def browse(asked: Annotated[BrowseIn, Query()]) -> dict[str, Any]:
        with turn:
            return asdict(parts["catalog"].browse(asked.to_request()))

    @app.get("/api/laptops/{laptop}")
    def details(laptop: Annotated[int, PathParam(ge=0, le=2**62)],
                use: Literal[tuple(PROFILES)] = "general",  # type: ignore[valid-type]
                currency: Literal["usd", "bdt"] = "usd") -> dict[str, Any]:
        try:
            with turn:
                return parts["catalog"].details(laptop, use, currency == "bdt")
        except KeyError:
            raise HTTPException(404, "There is no laptop with this number.") from None

    @app.post("/api/chat")
    def chat(body: ChatIn) -> dict[str, Any]:
        try:
            state = body.state.to_state()
            reply: Reply = understand(parts["assistant"], parts["reader"], body.message, state,
                                      turn)
        except (ValueError, KeyError, OverflowError):
            raise HTTPException(422, "The conversation state is not valid. Start over.") from None
        answer = asdict(parts["writer"].reword(body.message, reply))
        del answer["unread"]  # only used on the server
        return answer

    if page.is_dir():
        # Addresses of the page itself, so that a link or a reload works.
        @app.get("/laptops", include_in_schema=False)
        @app.get("/laptops/{laptop}", include_in_schema=False)
        def show_page(laptop: str = "") -> FileResponse:
            return FileResponse(page / "index.html")

        app.mount("/", StaticFiles(directory=page, html=True), name="page")
    return app


def read_env(path: Path) -> None:
    """Load KEY=value lines. Variables that are already set win."""
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, found, value = line.partition("=")
            if found and not line.lstrip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    read_env(ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False)


if __name__ == "__main__":
    main()
