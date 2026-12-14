"""Engine endpoints: kundali. Registered in server/app.py.

POST /v1/kundali/batch casts the chart of every instant in ``jds`` at one place
in one request (at most MAX_KUNDALIS), in order.

POST /v1/kundali casts one chart (rashi, the divisional charts, the Vimshottari
dasha list) for a place and an instant. It returns the facts of the chart only:
positions, signs, houses, nakshatras, dignities, retrograde, combustion, graha
yuddha, aspects and the dasha dates. No judgement is made here (no bala, no
yoga for a native, no suitability); a caller that wants one reads it off these
facts.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator, model_validator

from ..limits import _TIMEZONES, JD, Lat, Lon, _Strict

router = APIRouter()

_DATE = r"^\d{4}-\d{2}-\d{2}$"


class KundaliRequest(_Strict):
    """A chart for one instant at one place.

    The instant is either ``jd`` (UT Julian day) or ``birth`` (a naive local
    datetime 'YYYY-MM-DDTHH:MM:SS' in ``timezone``); exactly one. The place is
    given as coordinates and an IANA zone: the engine does not geocode.

    ``person`` adds what a birth chart carries: every divisional chart of
    SUPPORTED_VARGAS and the lifetime Mahadasha list; with ``dasha_from`` /
    ``dasha_to`` (dates) it also adds the Antardasha and Pratyantar Dasha
    periods of the Mahadashas that overlap them.
    """
    lat: Lat
    lon: Lon
    timezone: str = Field(max_length=64)
    jd: JD | None = None
    birth: str | None = Field(default=None, max_length=32)
    person: bool = False
    dasha_from: str | None = Field(default=None, pattern=_DATE)
    dasha_to: str | None = Field(default=None, pattern=_DATE)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v

    @model_validator(mode="after")
    def _consistent(self):
        if (self.jd is None) == (self.birth is None):
            raise ValueError("give exactly one of jd and birth")
        if (self.dasha_from or self.dasha_to) and not self.person:
            raise ValueError("dasha_from / dasha_to need person")
        return self


MAX_KUNDALIS = 200     # a chart is ~20 kB of JSON: 200 keep a response small


class KundaliBatchRequest(_Strict):
    """The charts of many instants at one place (no ``person`` extras)."""
    lat: Lat
    lon: Lon
    timezone: str = Field(max_length=64)
    jds: list[JD] = Field(min_length=1, max_length=MAX_KUNDALIS)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v


def _jsonable(value):
    """Sets (a sign's lords) as sorted lists, keys as text, tuples as lists."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    return value


def _place(lat: float, lon: float, tz: str):
    from astronomy.generic.place import Place
    place = object.__new__(Place)        # no timezone lookup: the caller's zone is used
    place.latitude, place.longitude = lat, lon
    place.city = place.state = place.country = "Unknown"
    place.timezone = tz
    return place


def _day(text):
    return dt.datetime.strptime(text, "%Y-%m-%d").date() if text else None


@router.post("/v1/kundali/batch")
def kundali_batch(req: KundaliBatchRequest):
    from astronomy.astrology.kundali import Kundali

    from ..app import _SWE

    place = _place(req.lat, req.lon, req.timezone)
    charts = []
    with _SWE:
        for jd in req.jds:
            k = Kundali(jd, None, place)
            charts.append(_jsonable({
                "jd": jd,
                "timezone": k.tz,
                "planet_data": k.planet_data,
                "houses": k.houses,
                "planet_speeds": k.planet_speeds,
                "planet_latitudes": k.planet_latitudes,
            }))
    return {"charts": charts}


@router.post("/v1/kundali")
def kundali(req: KundaliRequest):
    from astronomy.astrology.kundali import Kundali, PersonKundali
    from astronomy.astrology.varga import SUPPORTED_VARGAS
    from astronomy.generic.location import get_julian_day, local_to_utc

    from ..app import _SWE

    place = _place(req.lat, req.lon, req.timezone)
    if req.birth is not None:
        try:
            local = dt.datetime.fromisoformat(req.birth)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid_birth")
        if local.tzinfo is not None or not (1800 <= local.year < 2400):
            raise HTTPException(status_code=422, detail="invalid_birth")
        jd = get_julian_day(local_to_utc(local, req.timezone))
    else:
        jd = req.jd

    with _SWE:
        if req.person:
            # PersonKundali.__init__ geocodes a place name; the engine is given
            # coordinates, so the chart is cast by the base class and the
            # person's fields are set here.
            k = object.__new__(PersonKundali)
            Kundali.__init__(k, jd, None, place)
            k.birth_jd = jd
            k.place = place
            k.mahadasha_periods = None
            k.divisional_charts = {n: None for n in SUPPORTED_VARGAS if n != 1}
        else:
            k = Kundali(jd, None, place)

    out = {
        "jd": jd,
        "timezone": k.tz,
        "planet_data": k.planet_data,
        "houses": k.houses,
        "planet_speeds": k.planet_speeds,
        "planet_latitudes": k.planet_latitudes,
    }
    if req.person:
        out["mahadasha_periods"] = k.get_mahadasha_periods()
        out["divisional_charts"] = {
            n: {"planet_data": c.planet_data, "houses": c.houses}
            for n, c in ((n, k.get_divisional_chart(n)) for n in SUPPORTED_VARGAS if n != 1)
        }
        if req.dasha_from or req.dasha_to:
            out["dasha"] = k.get_mahadasha_periods(_day(req.dasha_from), _day(req.dasha_to))
    return _jsonable(out)


# -- small pure lookups: no ephemeris, so no _SWE lock ---------------------------

MAX_LOOKUPS = 5000


class NakshatraRequest(_Strict):
    """The nakshatra of each sidereal longitude in ``degrees``."""
    degrees: list[float] = Field(min_length=1, max_length=MAX_LOOKUPS)

    @field_validator("degrees")
    @classmethod
    def _finite(cls, v: list[float]) -> list[float]:
        import math
        if not all(math.isfinite(d) and 0.0 <= d < 360.0 for d in v):
            raise ValueError("degrees must be in [0, 360)")
        return v


@router.post("/v1/nakshatra")
def nakshatra(req: NakshatraRequest):
    from astronomy.astrology.nakshatra import Nakshatra
    out = []
    for d in req.degrees:
        n = Nakshatra(d)
        out.append({"name": n.get_nakshatra(), "number": n.get_nakshatra_num(),
                    "pada": n.get_nakshatra_pada(), "fraction": n.get_nak_fraction(),
                    "lord": n.lord})
    return {"nakshatras": out}


class VargaItem(_Strict):
    sign: int = Field(ge=0, le=11)
    degree: float = Field(ge=0.0, le=30.0, allow_inf_nan=False)
    varga: int = Field(ge=1, le=60)


class VargaRequest(_Strict):
    """The divisional sign (0..11) of each (natal sign, degree in sign, varga)."""
    items: list[VargaItem] = Field(min_length=1, max_length=MAX_LOOKUPS)


@router.post("/v1/varga")
def varga(req: VargaRequest):
    from astronomy.astrology.varga import SUPPORTED_VARGAS, divisional_sign
    if any(i.varga not in SUPPORTED_VARGAS for i in req.items):
        raise HTTPException(status_code=422, detail="unsupported_varga")
    return {"signs": [divisional_sign(i.sign, i.degree, i.varga) for i in req.items]}
