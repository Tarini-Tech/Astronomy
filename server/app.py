"""FastAPI app: the astronomy package over HTTP.

Auth is not done here. On Cloud Run the service is deployed with
--no-allow-unauthenticated, so Google's front end rejects any request without
a valid identity token for an account holding roles/run.invoker before it
reaches this process. This module only has to be safe with what is let through.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import threading

import swisseph as swe
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from astronomy.eclipse import Eclipse
from astronomy.ephemeris import (calculate_lagna, get_moonrise, get_moonset, get_planet_position,
                                  get_sunrise, get_sunset)

from .limits import (MAX_ECLIPSE_DAYS, DaysRequest, EclipsesRequest, PanchangRequest, PointsRequest,
                     PositionsRequest)
from .middleware import BodyLimit

log = logging.getLogger("astronomy.server")

SOURCE_URL = "https://github.com/Tarini-Tech/Astronomy"
ENGINE_COMMIT = os.environ.get("ENGINE_COMMIT", "unknown")
CHART_BODIES = ("Sun", "Moon", "Mars", "Mercury", "Venus", "Jupiter", "Saturn", "Rahu")

# Swiss Ephemeris keeps process-global state (sidereal mode, topocentre).
# One computation at a time keeps every answer independent of its neighbours.
_SWE = threading.Lock()

app = FastAPI(title="astronomy", docs_url=None, redoc_url=None,
              openapi_url="/v1/openapi.json")
app.add_middleware(BodyLimit)


def _error(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Field paths and error kinds only: never echo input values (birth data).
    fields = [{"loc": [str(p) for p in e.get("loc", ())], "type": e.get("type")}
              for e in exc.errors()[:20]]
    return JSONResponse({"error": "invalid_request", "fields": fields}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(exc.status_code, {404: "not_found", 405: "method_not_allowed"}
                  .get(exc.status_code, "http_error"))


@app.exception_handler(Exception)
async def _crash(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled %s", type(exc).__name__)   # no message: it may hold inputs
    return _error(500, "internal")


def _longitude(jd: float, graha: str) -> float:
    if graha == "Ketu":
        return (get_planet_position(jd, 0.0, 0.0, "Rahu") + 180.0) % 360.0
    return get_planet_position(jd, 0.0, 0.0, graha) % 360.0


@app.post("/v1/positions")
def positions(req: PositionsRequest):
    with _SWE:
        return {"positions": [{g: _longitude(jd, g) for g in req.grahas} for jd in req.jds]}


@app.post("/v1/lagna")
def lagna(req: PointsRequest):
    with _SWE:
        return {"lagnas": [calculate_lagna(p.jd, p.lon, p.lat) for p in req.points]}


@app.post("/v1/chart")
def chart(req: PointsRequest):
    out = []
    with _SWE:
        for p in req.points:
            pos, speed, blat = {"Asc": calculate_lagna(p.jd, p.lon, p.lat)}, {}, {}
            for body in CHART_BODIES:
                pos[body], blat[body], speed[body] = get_planet_position(p.jd, p.lat, p.lon, body, "full")
            pos["Ketu"] = (pos["Rahu"] + 180) % 360
            speed["Ketu"], blat["Ketu"] = speed["Rahu"], blat["Rahu"]
            out.append({"positions": pos, "speeds": speed, "latitudes": blat})
    return {"charts": out}


@app.post("/v1/days")
def days(req: DaysRequest):
    with _SWE:
        return {"days": [{"sunrise": get_sunrise(jd, req.lat, req.lon),
                          "sunset": get_sunset(jd, req.lat, req.lon),
                          "moonrise": get_moonrise(jd, req.lat, req.lon),
                          "moonset": get_moonset(jd, req.lat, req.lon)} for jd in req.jds]}


class _Place:
    def __init__(self, lat: float, lon: float, tz: str):
        self._ll, self._tz = (lat, lon), tz

    def ret_lat_long(self):
        return self._ll

    def ret_timezone(self):
        return self._tz


def _parse_local(text: str) -> dt.datetime | None:
    try:
        value = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if value.tzinfo is not None or not (1800 <= value.year < 2400):
        return None
    return value


def _jsonable(value):
    if isinstance(value, dt.datetime):
        return value.isoformat()
    return value


@app.post("/v1/eclipses")
def eclipses(req: EclipsesRequest):
    start, end = _parse_local(req.start), _parse_local(req.end)
    if start is None or end is None or end <= start:
        return _error(422, "invalid_range")
    if (end - start).days > MAX_ECLIPSE_DAYS:
        return _error(413, "range_too_long")
    with _SWE:
        found = Eclipse(start, end, _Place(req.lat, req.lon, req.timezone),
                        req.eclipse_type).get_eclipses()
    return {"eclipses": [{k: _jsonable(v) for k, v in e.items() if not k.startswith("_")}
                         for e in found]}


def _reference(text: str | None):
    if text is None:
        return None
    if len(text) == 10:
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            return False
    return _parse_local(text) or False


@app.post("/v1/panchang")
def panchang(req: PanchangRequest):
    """One local day: sunrise/sunset, the five limbs and their transitions,
    months, samvat, named muhurats, chaughadiya, hora, rahu kaal and the
    day's time slots, plus the ascendant spans when ``with_lagna``.

    Special yogas and doshas are interpretation and are not computed here:
    ``yogas_doshas`` is always empty.
    """
    from astronomy.astrology.panchang_core import compute_panchang_core
    try:
        day = dt.date.fromisoformat(req.date)
    except ValueError:
        return _error(422, "invalid_request")
    if not (1800 <= day.year < 2400):
        return _error(422, "invalid_request")
    if req.reference == "sunrise":
        from astronomy.astrology.panchang_core import sunrise_reference_datetime
        with _SWE:
            reference = sunrise_reference_datetime(req.lat, req.lon, day, req.timezone)
    else:
        reference = _reference(req.reference)
    if reference is False:
        return _error(422, "invalid_request")
    with _SWE:
        core, ctx = compute_panchang_core(req.lat, req.lon, day, req.timezone, reference,
                                          with_lagna=req.with_lagna,
                                          local_day_anchor=req.local_day_anchor)
    return {"core": core, "ctx": ctx}


def _package_version() -> str:
    import tomllib
    from pathlib import Path
    try:
        meta = tomllib.loads((Path(__file__).resolve().parent.parent / "pyproject.toml").read_text())
        return meta["project"]["version"]
    except (OSError, KeyError, ValueError):
        return "unknown"


@app.get("/v1/version")
def version():
    package = _package_version()
    return {"engine_commit": ENGINE_COMMIT, "astronomy": package,
            "swisseph": swe.version, "ayanamsa": "Lahiri", "node": "mean"}


@app.get("/source")
def source():
    """AGPL-3.0 §13: the exact source of what this instance runs."""
    return {"license": "AGPL-3.0-or-later", "repository": SOURCE_URL, "commit": ENGINE_COMMIT,
            "url": f"{SOURCE_URL}/tree/{ENGINE_COMMIT}"}


# Not /healthz: Cloud Run reserves paths ending in "z" and answers them
# with 404 at Google's front end, before the request reaches this app.
from .routes import kundali as _r_kundali, timings as _r_timings, transitions as _r_transitions  # noqa: E402

for _r in (_r_kundali, _r_transitions, _r_timings):
    app.include_router(_r.router)


@app.get("/health")
def health():
    return {"ok": True}
