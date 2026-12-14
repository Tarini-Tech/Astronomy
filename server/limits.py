"""Request models and hard limits for the HTTP service.

Every request body is validated here before it reaches the ephemeris: unknown
fields are refused, numbers are range-checked and every list is capped, so no
request can make one instance compute for long or allocate much.
"""
from __future__ import annotations

from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_BODY_BYTES = 1 << 20      # 1 MiB
MAX_INSTANTS = 5000           # per request, every endpoint
MAX_ECLIPSE_DAYS = 400        # span of one /v1/eclipses request
MAX_GRAHAS = 9

JD_MIN = 2378496.5            # 1800-01-01 00:00 UT
JD_MAX = 2597641.5            # 2400-01-01 00:00 UT

GRAHA_NAMES = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
Graha = Literal["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]

JD = Annotated[float, Field(ge=JD_MIN, le=JD_MAX, allow_inf_nan=False)]
Lat = Annotated[float, Field(ge=-90.0, le=90.0, allow_inf_nan=False)]
Lon = Annotated[float, Field(ge=-180.0, le=180.0, allow_inf_nan=False)]

_TIMEZONES = frozenset(available_timezones())


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Point(_Strict):
    jd: JD
    lat: Lat
    lon: Lon


class PositionsRequest(_Strict):
    """Sidereal longitudes of ``grahas`` at each UT Julian day of ``jds``."""
    jds: list[JD] = Field(min_length=1, max_length=MAX_INSTANTS)
    grahas: list[Graha] = Field(default=list(GRAHA_NAMES), min_length=1, max_length=MAX_GRAHAS)


class PointsRequest(_Strict):
    """Used by /v1/lagna and /v1/chart: one answer per point."""
    points: list[Point] = Field(min_length=1, max_length=MAX_INSTANTS)


class DaysRequest(_Strict):
    """Sunrise and sunset after each UT Julian day of ``jds`` at one place."""
    jds: list[JD] = Field(min_length=1, max_length=MAX_INSTANTS)
    lat: Lat
    lon: Lon


class EclipsesRequest(_Strict):
    """Eclipses between two naive local datetimes ('YYYY-MM-DDTHH:MM:SS')."""
    start: str = Field(max_length=32)
    end: str = Field(max_length=32)
    lat: Lat
    lon: Lon
    timezone: str = Field(max_length=64)
    eclipse_type: Literal["both", "solar", "lunar"] = "both"

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v


class PanchangRequest(_Strict):
    """The panchang of one local day at one place.

    ``reference`` optionally picks the panchang day instead of ``date``: a
    naive local datetime ('YYYY-MM-DDTHH:MM:SS'), a date, or "sunrise" for
    one second past ``date``'s local sunrise.
    """
    lat: Lat
    lon: Lon
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    timezone: str = Field(max_length=64)
    reference: str | None = Field(default=None, max_length=32)
    with_lagna: bool = False
    local_day_anchor: bool = True

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in _TIMEZONES:
            raise ValueError("unknown IANA timezone")
        return v
