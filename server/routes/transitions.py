"""Engine endpoints: transitions. Registered in server/app.py.

POST /v1/transitions/<kind> answers where something changes within a span:

    ascendant      the ascendant's sign changes (calculate_ascendant_transitions)
    navamsha       the navamsha lagna's changes (get_navamsha_transitions)
    sunrise        every sunrise in a span (calculate_sunrise_transitions)
    crossings      graha boundary crossings, a boundary set per group of grahas
    tithi          the days a named tithi (amavasya, purnima) is observed
    sankranti      the sun's ingresses into each rashi
    day-windows    sunrise, sunset, muhurtas and named moments of civil days
    angle          the next instant the moon-sun elongation or the moon's longitude
                   reaches a degree
    observance-day the civil day whose sunrise falls inside a span

Facts only; no judgement is made here. Every span is capped (MAX_SPAN_DAYS) and
so is the work a crossings request may ask for (MAX_CROSSING_SAMPLES), so no
request can make one instance compute for long.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import Field, field_validator

from ..limits import _TIMEZONES, JD, MAX_GRAHAS, Graha, Lat, Lon, _Strict

router = APIRouter()

MAX_SPAN_DAYS = 800               # of any one span, in days
MAX_BOUNDARIES = 500              # per boundary set of /crossings
MAX_CROSSING_SETS = 9
MAX_CROSSING_SAMPLES = 400_000    # estimated ephemeris reads of one /crossings request
MAX_DAYS = 400                    # civil days of one /day-windows request
MAX_SPANS = 200                   # spans of one /ascendant or /sankranti request
MAX_TOTAL_SPAN_DAYS = 4000        # their days together
MOMENTS = ("sunrise", "pradosh", "karva_puja", "moonrise", "purvahna", "madhyahna",
           "aparahna", "kutapa", "rohina", "nishita")
Moment = Annotated[str, Field(pattern="^(" + "|".join(MOMENTS) + ")$")]
_DATE = r"^\d{4}-\d{2}-\d{2}$"


def _error(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def _bad_span(start: float, end: float):
    """The error response for a span the engine will not compute, else None."""
    if end <= start:
        return _error(422, "invalid_range")
    if end - start > MAX_SPAN_DAYS:
        return _error(413, "range_too_long")
    return None


def _bad_spans(spans):
    """_bad_span over every span, and over their days together."""
    for sp in spans:
        bad = _bad_span(sp.start_jd, sp.end_jd)
        if bad:
            return bad
    if sum(sp.end_jd - sp.start_jd for sp in spans) > MAX_TOTAL_SPAN_DAYS:
        return _error(413, "range_too_long")
    return None


def _place(lat: float, lon: float, tz: str | None = None):
    """A Place without the timezone lookup: the transitions read the
    coordinates (and a zone, where one is given) and nothing else."""
    from astronomy.generic.place import Place
    place = object.__new__(Place)
    place.latitude, place.longitude, place.timezone = lat, lon, tz
    place.city = place.state = place.country = "Unknown"
    return place


class _Span(_Strict):
    start_jd: JD
    end_jd: JD


class PlaceSpan(_Span):
    lat: Lat
    lon: Lon


class AscendantRequest(_Strict):
    """The ascendant's sign changes over each of ``spans``, at one place."""
    lat: Lat
    lon: Lon
    spans: list[_Span] = Field(min_length=1, max_length=MAX_SPANS)


class CrossingSet(_Strict):
    grahas: list[Graha] = Field(min_length=1, max_length=MAX_GRAHAS)
    boundaries: list[Annotated[float, Field(ge=0.0, le=360.0, allow_inf_nan=False)]] = Field(
        min_length=1, max_length=MAX_BOUNDARIES)


class CrossingsRequest(_Span):
    """Per set, the instants in (start_jd, end_jd) at which one of its grahas
    crosses one of its boundaries (degrees)."""
    sets: list[CrossingSet] = Field(min_length=1, max_length=MAX_CROSSING_SETS)


class SankrantiWindow(_Span):
    """The sankrantis in [start_jd, end_jd); ``previous`` is the one before
    start_jd, if known, to bracket the first search."""
    previous: JD | None = None


class SankrantiRequest(_Strict):
    windows: list[SankrantiWindow] = Field(min_length=1, max_length=MAX_SPANS)


class _Zoned(_Strict):
    lat: Lat
    lon: Lon
    timezone: str = Field(max_length=64)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v


class TithiRequest(_Zoned):
    """The observance days of a tithi in [start, end) (dates; end exclusive)."""
    start: str = Field(pattern=_DATE)
    end: str = Field(pattern=_DATE)
    tithi: str = Field(pattern="^(amavasya|purnima)$")


class DayWindowsRequest(_Zoned):
    """Per civil day (dates) at one place: sunrise, sunset and the next
    sunrise; optionally the 30 muhurtas and named moments."""
    days: list[str] = Field(min_length=1, max_length=MAX_DAYS)
    moments: list[Moment] = Field(default=[], max_length=len(MOMENTS))
    muhurtas: bool = False


class AngleItem(_Strict):
    angle: Literal["moon_sun_elongation", "moon_longitude"]
    degree: Annotated[float, Field(ge=0.0, lt=360.0, allow_inf_nan=False)]
    jd_from: JD


class AngleRequest(_Strict):
    lat: Lat
    lon: Lon
    items: list[AngleItem] = Field(min_length=1, max_length=MAX_SPANS)


class ObservanceRequest(_Strict):
    """Per span, the observance day at one place: the day whose sunrise is
    inside [start_jd, end_jd)."""
    lat: Lat
    lon: Lon
    timezone: str = Field(max_length=64)
    spans: list[_Span] = Field(min_length=1, max_length=MAX_SPANS)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v


def _day(text: str) -> dt.date | None:
    try:
        d = dt.date.fromisoformat(text)
    except ValueError:
        return None
    return d if 1800 <= d.year < 2400 else None


@router.post("/v1/transitions/ascendant")
def ascendant(req: AscendantRequest):
    """{"transitions": [[[jd, sign, degree in sign], ...] per span]}, each as
    calculate_ascendant_transitions."""
    bad = _bad_spans(req.spans)
    if bad:
        return bad
    from astronomy.astrology.transitions import calculate_ascendant_transitions
    from ..app import _SWE
    place = _place(req.lat, req.lon)
    with _SWE:
        found = [calculate_ascendant_transitions(place, sp.start_jd, sp.end_jd) for sp in req.spans]
    return {"transitions": found}


@router.post("/v1/transitions/navamsha")
def navamsha(req: PlaceSpan):
    """get_navamsha_transitions; 501 while the engine does not implement it."""
    bad = _bad_span(req.start_jd, req.end_jd)
    if bad:
        return bad
    from astronomy.astrology.transitions import get_navamsha_transitions
    from ..app import _SWE
    try:
        with _SWE:
            found = get_navamsha_transitions(req.start_jd, req.end_jd, _place(req.lat, req.lon))
    except NotImplementedError:
        return _error(501, "not_implemented")
    return {"transitions": [{k: (v.isoformat() if isinstance(v, dt.datetime) else v)
                             for k, v in t.items()} for t in found]}


@router.post("/v1/transitions/sunrise")
def sunrise(req: PlaceSpan):
    """[[sunrise jd + one minute], ...] as calculate_sunrise_transitions."""
    bad = _bad_span(req.start_jd, req.end_jd)
    if bad:
        return bad
    from astronomy.astrology.transitions import calculate_sunrise_transitions
    from ..app import _SWE
    with _SWE:
        found = calculate_sunrise_transitions(_place(req.lat, req.lon), req.start_jd, req.end_jd)
    return {"sunrises": found}


def _crossing_samples(req: CrossingsRequest) -> float:
    """The ephemeris reads graha_boundary_crossings would make for ``req``,
    from its own sampling step: the narrowest gap between a set's boundaries
    over the fastest graha's motion, so close boundaries cost many reads."""
    from astronomy.astrology.transitions import (GRAHA_NAKSHATRA_STEP, MAX_DAILY_MOTION,
                                                 normalise_boundaries)
    total = 0.0
    for s in req.sets:
        bounds = normalise_boundaries(s.boundaries)
        if not bounds:
            continue
        gaps = [b - a for a, b in zip(bounds, bounds[1:])] + [bounds[0] + 360.0 - bounds[-1]]
        step = min(GRAHA_NAKSHATRA_STEP, 0.9 * min(gaps) / MAX_DAILY_MOTION)
        total += len(s.grahas) * (req.end_jd - req.start_jd) / step
    return total


@router.post("/v1/transitions/crossings")
def crossings(req: CrossingsRequest):
    """{"crossings": [[[jd, graha, arc start before, arc start after], ...]
    per set]}, each as graha_boundary_crossings."""
    bad = _bad_span(req.start_jd, req.end_jd)
    if bad:
        return bad
    if _crossing_samples(req) > MAX_CROSSING_SAMPLES:
        return _error(413, "too_much_work")
    from astronomy.astrology.transitions import graha_boundary_crossings
    from ..app import _SWE
    with _SWE:
        found = [graha_boundary_crossings(req.start_jd, req.end_jd, tuple(s.grahas), s.boundaries)
                 for s in req.sets]
    return {"crossings": found}


@router.post("/v1/transitions/sankranti")
def sankranti(req: SankrantiRequest):
    """{"sankrantis": [per window the entries of sankrantis_between: {jd_utc,
    rashi_index, rashi, from_rashi, name}]}."""
    bad = _bad_spans(req.windows)
    if bad:
        return bad
    from astronomy.astrology.sankranti import sankrantis_between
    from ..app import _SWE
    try:
        with _SWE:
            found = [sankrantis_between(w.start_jd, w.end_jd, w.previous) for w in req.windows]
    except ValueError:
        return _error(422, "invalid_previous")
    return {"sankrantis": found}


@router.post("/v1/transitions/tithi")
def tithi(req: TithiRequest):
    """The entries of next_tithi_occurrences, observance_date as 'YYYY-MM-DD'."""
    start, end = _day(req.start), _day(req.end)
    if start is None or end is None or end <= start:
        return _error(422, "invalid_range")
    if (end - start).days > MAX_SPAN_DAYS:
        return _error(413, "range_too_long")
    from astronomy.astrology.transitions import next_tithi_occurrences
    from ..app import _SWE
    with _SWE:
        found = next_tithi_occurrences(_place(req.lat, req.lon, req.timezone), start, end,
                                       req.tithi, None, timezone=req.timezone)
    return {"occurrences": [{**o, "observance_date": o["observance_date"].isoformat()}
                            for o in found]}


@router.post("/v1/transitions/day-windows")
def day_windows(req: DayWindowsRequest):
    """One entry per day of ``days``, in order: {"bounds": [sunrise, sunset,
    next sunrise], "muhurtas": [30 muhurtas] when asked, "windows": {moment:
    [start_jd, end_jd] | null}} as astrology.day_windows reads them."""
    days = [_day(t) for t in req.days]
    if any(d is None for d in days):
        return _error(422, "invalid_request")
    from astronomy.astrology import day_windows as W
    from ..app import _SWE
    out = []
    with _SWE:
        for d in days:
            entry = {"bounds": list(W.day_bounds(d, req.lat, req.lon, req.timezone))}
            if req.muhurtas:
                entry["muhurtas"] = W.day_muhurtas(d, req.lat, req.lon, req.timezone)
            windows = {}
            for m in req.moments:
                w = W.moment_window(d, m, req.lat, req.lon, req.timezone)
                windows[m] = None if w is None else list(w)
            entry["windows"] = windows
            out.append(entry)
    return {"days": out}


@router.post("/v1/transitions/angle")
def angle(req: AngleRequest):
    """``next_angle_crossing(angle, degree, jd_from, lat, lon)`` per item."""
    from astronomy.astrology.transitions import (moon_longitude, moon_sun_elongation,
                                                 next_angle_crossing)
    from ..app import _SWE
    fns = {"moon_sun_elongation": moon_sun_elongation, "moon_longitude": moon_longitude}
    out = []
    with _SWE:
        for it in req.items:
            try:
                out.append(next_angle_crossing(fns[it.angle], it.degree, it.jd_from,
                                               req.lat, req.lon))
            except RuntimeError:
                return _error(422, "no_crossing")
    return {"jds": out}


@router.post("/v1/transitions/observance-day")
def observance_day(req: ObservanceRequest):
    """``_observance_day_for_span(place, start, end, timezone)`` per span:
    the date as 'YYYY-MM-DD' and the sunrise (UT Julian day, null on a kshaya tithi)."""
    bad = _bad_spans(req.spans)
    if bad:
        return bad
    from astronomy.astrology.transitions import _observance_day_for_span
    from ..app import _SWE
    place, out = _place(req.lat, req.lon, req.timezone), []
    with _SWE:
        for sp in req.spans:
            d, sunrise = _observance_day_for_span(place, sp.start_jd, sp.end_jd, req.timezone)
            out.append({"date": d.isoformat(), "sunrise_jd": sunrise})
    return {"days": out}
