"""Engine endpoints: timings. Registered in server/app.py.

Every endpoint answers a batch, in the order asked, and holds the Swiss
Ephemeris lock (server.app._SWE) while it computes.

    POST /v1/panchang/at         the five limbs at each instant
    POST /v1/panchang/segments   limb segments over a window (get_panchangs)
    POST /v1/panchang/slots      a panchang day's slots (day_slots.compute_days)
    POST /v1/timings/at          hora, chaughadiya and special muhurats at each instant
    POST /v1/timings/day         a day's whole muhurat data from its sunrise and sunset
    POST /v1/muhurats/named      the 30 named muhurats of each date
    POST /v1/muhurats/ahoratra   the 30 muhurats from sunrise, sunset, next sunrise
    POST /v1/months              amanta and purnimanta month names at each instant
    POST /v1/combustion/intervals   combustion intervals of grahas over a range
    POST /v1/combustion/status      combustion status of a graha at each instant
    POST /v1/retrograde/intervals   retrograde (vakri) intervals of grahas over a range

Interpretation (what a muhurat or limb means for an act) is not computed here.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal

from fastapi import APIRouter
from pydantic import Field, field_validator

from ..limits import _TIMEZONES, JD, MAX_INSTANTS, Lat, Lon, _Strict

router = APIRouter()

MAX_DAYS = 400                # days per request: each is a table of slots
MAX_MONTHS = 400              # month names are searched, not read off a table
MAX_COMBUSTION_DAYS = 3000    # range of /v1/combustion/intervals, in days
MAX_COMBUSTION_GRAHAS = 6

Weekday = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CombustibleGraha = Literal["Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
_ISO = "%Y-%m-%dT%H:%M:%S"


def _known_zone(v: str) -> str:
    if v not in _TIMEZONES:
        raise ValueError("unknown IANA timezone")
    return v


class _Located(_Strict):
    lat: Lat
    lon: Lon
    timezone: str = Field(default="UTC", max_length=64)

    @field_validator("timezone")
    @classmethod
    def _zone(cls, v: str) -> str:
        return _known_zone(v)


class AtRequest(_Located):
    """One answer per UT Julian day of ``jds`` at one place."""
    jds: list[JD] = Field(min_length=1, max_length=MAX_INSTANTS)


class SegmentsRequest(_Located):
    """Limb segments between two zoned datetimes (ISO 8601 with an offset)."""
    start: str = Field(max_length=40)
    end: str = Field(max_length=40)


class SlotDay(_Strict):
    sunrise: str = Field(max_length=40)        # ISO 8601, with an offset
    next_sunrise: str = Field(max_length=40)


class SlotsRequest(_Located):
    days: list[SlotDay] = Field(min_length=1, max_length=MAX_DAYS)


class DayTimes(_Strict):
    julian_date: JD
    sunrise: JD
    sunset: JD
    next_sunrise: JD
    prev_sunset: JD
    vaara: Weekday


class DayRequest(_Located):
    days: list[DayTimes] = Field(min_length=1, max_length=MAX_DAYS)


class NamedRequest(_Located):
    dates: list[str] = Field(min_length=1, max_length=MAX_DAYS)    # 'YYYY-MM-DD'

    @field_validator("dates")
    @classmethod
    def _dates(cls, v: list[str]) -> list[str]:
        for text in v:
            day = dt.date.fromisoformat(text)
            if len(text) != 10 or not 1800 <= day.year < 2400:
                raise ValueError("expected YYYY-MM-DD between 1800 and 2399")
        return v


class AhoratraDay(_Strict):
    sunrise: str = Field(max_length=40)        # ISO 8601, with an offset
    sunset: str = Field(max_length=40)
    next_sunrise: str = Field(max_length=40)


class AhoratraRequest(_Strict):
    days: list[AhoratraDay] = Field(min_length=1, max_length=MAX_DAYS)


class MonthsRequest(_Located):
    jds: list[JD] = Field(min_length=1, max_length=MAX_MONTHS)


class CombustionRequest(_Located):
    start_jd: JD
    end_jd: JD
    grahas: list[CombustibleGraha] = Field(min_length=1, max_length=MAX_COMBUSTION_GRAHAS)


RetrogradeGraha = Literal["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]


class RetrogradeRequest(_Located):
    start_jd: JD
    end_jd: JD
    grahas: list[RetrogradeGraha] = Field(min_length=1, max_length=5)


class CombustionItem(_Strict):
    graha: CombustibleGraha
    jd: JD


class CombustionStatusRequest(_Located):
    items: list[CombustionItem] = Field(min_length=1, max_length=MAX_INSTANTS)


def _place(req):
    """A real ``Place`` in the request's zone: the transition code checks the
    type, and answers "Invalid Place" (so None) for anything else."""
    return _real_place(req)


def _real_place(req):
    """A ``Place`` (get_panchangs checks the type) in the request's zone."""
    from astronomy.generic.place import Place
    place = Place(latitude=req.lat, longitude=req.lon)
    place.timezone = req.timezone
    return place


def _aware(text: str) -> dt.datetime | None:
    try:
        value = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if value.tzinfo is None or not 1800 <= value.year < 2400:
        return None
    return value


def _invalid():
    from ..app import _error
    return _error(422, "invalid_request")


# -- the five limbs ---------------------------------------------------------

@router.post("/v1/panchang/at")
def panchang_at(req: AtRequest):
    """The five limbs at each instant, as ``Panchang(place, jd)`` reads them."""
    from astronomy.astrology.panchang import Panchang
    from ..app import _SWE
    place, out = _place(req), []
    with _SWE:
        for jd in req.jds:
            p = Panchang(place, jd)
            number, fraction = p.pchg_tithi.get_tithi()
            out.append({
                "jd": jd, "moon": p.ret_moon(), "sun": p.ret_sun(),
                "tithi": {"name": p.ret_tithi(), "number": number, "fraction": fraction,
                          "paksha": p.ret_paksha()},
                "nakshatra": {"name": p.ret_nakshatra(),
                              "number": p.pchg_nakshatra.get_nakshatra_num(),
                              "pada": p.ret_nakshatra_pada()},
                "yoga": {"name": p.ret_yoga()},
                "karana": {"name": p.ret_karana()},
                "vaar": {"name": p.ret_vaar(), "number": p.pchg_vaar.get_var_num()},
            })
    return {"panchangs": out}


@router.post("/v1/panchang/segments")
def panchang_segments(req: SegmentsRequest):
    """``get_panchangs(start, end, place)``: one segment per limb element."""
    from astronomy.astrology.panchang import get_panchangs
    from ..app import _SWE
    start, end = _aware(req.start), _aware(req.end)
    if start is None or end is None:
        return _invalid()
    if (end - start).days > MAX_DAYS:
        from ..app import _error
        return _error(413, "range_too_long")
    with _SWE:
        found = get_panchangs(start, end, _real_place(req))
    return {"segments": [{**{k: v for k, v in s.items() if not k.endswith("_dt")},
                          "start_local": s["start_local_dt"].isoformat(),
                          "end_local": s["end_local_dt"].isoformat()} for s in found]}


@router.post("/v1/panchang/slots")
def panchang_slots(req: SlotsRequest):
    """``day_slots.compute_days``: the slots of consecutive panchang days."""
    from astronomy.astrology.day_slots import compute_days
    from ..app import _SWE
    days = []
    for d in req.days:
        a, b = _aware(d.sunrise), _aware(d.next_sunrise)
        if a is None or b is None:
            return _invalid()
        days.append((a, b))
    with _SWE:
        per_day = compute_days(req.lat, req.lon, req.timezone, days)
    return {"days": [[{**s, "start_utc": s["start_utc"].isoformat(),
                       "end_utc": s["end_utc"].isoformat()} for s in day] for day in per_day]}


# -- day timings --------------------------------------------------------------

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _bracket(jd: float, lat: float, lon: float):
    """(sunrise, sunset, next sunrise, previous sunset) around ``jd``: the
    first sunrise after it, and the others from that one."""
    from astronomy.astrology.ephemeris import get_sunrise, get_sunset
    sunrise = get_sunrise(jd, lat, lon)
    sunset = get_sunset(jd, lat, lon)
    if sunset < sunrise:
        sunset = get_sunset(sunrise, lat, lon)
    return (float(sunrise), float(sunset), float(get_sunrise(sunset + 0.25, lat, lon)),
            float(get_sunset(sunrise - 0.5, lat, lon)))


def _timings_at(jd: float, lat: float, lon: float) -> dict:
    """Hora planet, chaughadiya and whether ``jd`` is inside each special
    muhurat. A part that cannot be computed is null / false."""
    from astronomy.astrology.chaughadi import Chaughadiya
    from astronomy.astrology.hora import Hora
    from astronomy.generic.location import revjul
    out = {"hora_planet": None, "chaughadi": None, "abhijit": False, "brahma": False,
           "vijaya": False, "gaudhuli": False}
    try:
        out["hora_planet"] = str(Hora(jd, lat, lon).get_hora_for_time(jd)[0])
    except Exception:
        pass
    try:
        sunrise, sunset, next_sunrise, prev_sunset = _bracket(jd, lat, lon)
        year, month, day, _hour = revjul(jd)
        vaara = _WEEKDAYS[dt.date(year, month, day).weekday()]
        ch = Chaughadiya(lat, lon, jd, sunrise, sunset, next_sunrise, prev_sunset, vaara)
    except Exception:
        return out
    for key, call in (("chaughadi", lambda: ch.get_chaughadi_type(jd, lat, lon)),
                      ("abhijit", lambda: bool(ch.is_abhijit_muhurat(jd, sunrise))),
                      ("brahma", lambda: bool(ch.is_brahma_muhurat(jd, sunrise))),
                      ("vijaya", lambda: bool(ch.is_vijaya_muhurat(jd, sunrise)))):
        try:
            out[key] = call()
        except Exception:
            pass
    out["chaughadi"] = str(out["chaughadi"]) if out["chaughadi"] else None
    try:
        info = ch.get_gaudhuli_muhurat_info()
        if info and info.get("is_available"):
            start, end = info.get("gaudhuli_start_jd"), info.get("gaudhuli_end_jd")
            if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                out["gaudhuli"] = bool(start <= jd <= end)
    except Exception:
        pass
    return out


@router.post("/v1/timings/at")
def timings_at(req: AtRequest):
    from ..app import _SWE
    with _SWE:
        return {"timings": [_timings_at(jd, req.lat, req.lon) for jd in req.jds]}


@router.post("/v1/timings/day")
def timings_day(req: DayRequest):
    """Per day, from its sunrise, sunset and weekday: ``muhurat_data`` (what
    ``Chaughadiya(...).muhurat_data`` holds: the time slots, the chaughadi
    table, brahma, abhijit, vijaya and gaudhuli muhurats, rahu, gulika,
    yamaganda and dur muhurat) and the parts a caller may want on their own:
    ``rahu_kaal``, ``chaughadi_table``, ``abhijit`` and ``vijaya`` as
    [start_jd, end_jd], ``brahma`` and ``gaudhuli`` as their info dicts."""
    from astronomy.astrology.chaughadi import Chaughadiya
    from ..app import _SWE
    out = []
    with _SWE:
        for d in req.days:
            c = Chaughadiya(req.lat, req.lon, d.julian_date, d.sunrise, d.sunset,
                            d.next_sunrise, d.prev_sunset, d.vaara)
            out.append({
                "muhurat_data": c.muhurat_data,
                "rahu_kaal": c.get_rahu_kaal(d.sunrise, d.vaara),
                "chaughadi_table": c.get_chaughadi_table(d.julian_date, req.lat, req.lon),
                "abhijit": list(c.get_abhijit_muhurat(d.sunrise)),
                "brahma": c.get_brahma_muhurat_info(d.sunrise),
                "gaudhuli": c.get_gaudhuli_muhurat_info(),
                "vijaya": list(c.get_vijaya_muhurat(d.sunrise)),
            })
    return {"days": out}


# -- named muhurats and months -------------------------------------------------

@router.post("/v1/muhurats/named")
def muhurats_named(req: NamedRequest):
    """``get_named_muhurats(date, (lat, lon))`` per date; null for a date that
    cannot be computed."""
    from astronomy.astrology.named_muhurats import get_named_muhurats
    from ..app import _SWE
    out = []
    with _SWE:
        for text in req.dates:
            try:
                out.append(get_named_muhurats(dt.date.fromisoformat(text), (req.lat, req.lon)))
            except Exception:
                out.append(None)
    return {"days": out}


@router.post("/v1/muhurats/ahoratra")
def muhurats_ahoratra(req: AhoratraRequest):
    """``ahoratra_muhurats`` per day. Pure arithmetic on the instants given."""
    from astronomy.astrology.named_muhurats import ahoratra_muhurats
    out = []
    for d in req.days:
        a, b, c = _aware(d.sunrise), _aware(d.sunset), _aware(d.next_sunrise)
        if a is None or b is None or c is None:
            return _invalid()
        out.append([{**m, "start": m["start"].isoformat(), "end": m["end"].isoformat()}
                    for m in ahoratra_muhurats(a, b, c)])
    return {"days": out}


@router.post("/v1/months")
def months(req: MonthsRequest):
    """``month.get_month_names(place, jd)`` at each instant: the amanta and
    purnimanta month, their period and the adhika flag; null where it fails."""
    from astronomy.astrology.month import get_month_names
    from ..app import _SWE
    place = _place(req)
    with _SWE:
        return {"months": [get_month_names(place, jd) for jd in req.jds]}


# -- combustion -----------------------------------------------------------------

@router.post("/v1/combustion/intervals")
def combustion_intervals(req: CombustionRequest):
    """``find_combustion_intervals(start, end, graha, place)`` per graha.
    The local datetimes of each interval are ISO strings in the request's zone."""
    from astronomy.astrology.combustion import find_combustion_intervals
    from ..app import _SWE, _error
    if req.end_jd <= req.start_jd or req.end_jd - req.start_jd > MAX_COMBUSTION_DAYS:
        return _error(422, "invalid_range")
    place, out = _place(req), {}
    with _SWE:
        for graha in dict.fromkeys(req.grahas):
            out[graha] = [{**{k: v for k, v in iv.items() if not k.endswith("_dt")},
                           "start_local": iv["start_local_dt"].isoformat(),
                           "end_local": iv["end_local_dt"].isoformat()}
                          for iv in find_combustion_intervals(req.start_jd, req.end_jd,
                                                              graha, place)]
    return {"intervals": out}


@router.post("/v1/retrograde/intervals")
def retrograde_intervals(req: RetrogradeRequest):
    """``find_retrograde_intervals(start, end, graha, place)`` per graha. The
    local datetimes of each interval are ISO strings in the request's zone."""
    from astronomy.astrology.retrograde import find_retrograde_intervals
    from ..app import _SWE, _error
    if req.end_jd <= req.start_jd or req.end_jd - req.start_jd > MAX_COMBUSTION_DAYS:
        return _error(422, "invalid_range")
    place, out = _place(req), {}
    with _SWE:
        for graha in dict.fromkeys(req.grahas):
            out[graha] = [{**{k: v for k, v in iv.items() if not k.endswith("_dt")},
                           "start_local": iv["start_local_dt"].isoformat(),
                           "end_local": iv["end_local_dt"].isoformat()}
                          for iv in find_retrograde_intervals(req.start_jd, req.end_jd,
                                                              graha, place)]
    return {"intervals": out}


@router.post("/v1/combustion/status")
def combustion_status(req: CombustionStatusRequest):
    """``get_combustion_status(graha, jd, lat, lon)`` for each item."""
    from astronomy.astrology.combustion import get_combustion_status
    from ..app import _SWE
    with _SWE:
        return {"statuses": [get_combustion_status(i.graha, i.jd, req.lat, req.lon)
                             for i in req.items]}
