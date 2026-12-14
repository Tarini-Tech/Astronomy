"""Classical 30-muhurat-per-ahoratra enumeration.

Each Vedic day (ahoratra) is partitioned into 15 day-time muhurats
(sunrise → sunset) and 15 night-time muhurats (sunset → next sunrise),
yielding 30 named slots in total. Day muhurat lengths are
``(sunset_jd - sunrise_jd) / 15``; night muhurat lengths are
``(next_sunrise_jd - sunset_jd) / 15`` — the same divisor convention
``Chaughadiya`` uses for ghati / night-ghati segmentation
(see ``chaughadi.py``).

Names are Muhurta Chintamani's own, in its order: MC 6.52 for the day,
MC 6.53 for the night. They match the ``rdfs:label`` of the ``va:Muhurta``
individuals in ``ontology/abox/muhurta.ttl`` (IRI ``va:Muhurta_<name>``).
No muhurat carries a blanket auspicious/inauspicious label: MC gives
none. What MC grades is a muhurat on a given weekday (MC 6.54), and that
lives in the graph, not here.

This module's public function ``get_named_muhurats`` is intentionally
``swisseph``-free at the call site — heavy ephemeris work happens
inside the lazily-imported ``ephemeris`` helpers and only when this
function is actually invoked. Tests that exercise the rule engine can
hand-build the returned dicts without importing ``swisseph`` at all.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


# Day muhurats (sunrise → sunset), MC 6.52, in order.
DAY_MUHURATS: tuple[str, ...] = (
    "Girisha", "Bhujaga", "Mitra", "Pitrya", "Vasu",
    "Ambu", "Vishve", "Abhijit", "Vidhata", "Indra",
    "Indranala", "Nirriti", "Udakanatha", "Aryama", "Bhaga",
)

# Night muhurats (sunset → next sunrise), MC 6.53, in order.
NIGHT_MUHURATS: tuple[str, ...] = (
    "Shiva", "Ajapada", "Ahirbudhnya", "Pusha", "Ashvi",
    "Yama", "Agni", "Brahma", "Chandra", "Aditi",
    "Jiva", "Vishnu", "Arka", "Tvashtra", "Marut",
)


def _date_to_jd(date_obj, lon: float = 0.0) -> float:
    """Julian date of LOCAL MEAN MIDNIGHT opening ``date`` at longitude ``lon``.

    ``ephemeris.get_sunrise`` / ``get_sunset`` return the NEXT event after
    the jd they are given, so the anchor must precede the date's own
    sunrise. It used to be noon UT, which is after sunrise everywhere east
    of about 90 W: in New Delhi and Rotterdam alike, 2026-10-15 returned the
    muhurats of 2026-10-16 (lagna_windows.py documents the same trap).
    Mean midnight (00:00 UT shifted by lon/15 hours) is before sunrise at
    every non-polar latitude.
    """
    from muhurat_core.generic.location import julday

    if isinstance(date_obj, str):
        from datetime import date as _date
        date_obj = _date.fromisoformat(date_obj)
    return julday(date_obj.year, date_obj.month, date_obj.day, 0.0) - lon / 360.0


def _resolve_place(place: Any) -> tuple[float, float]:
    """Coerce a place-ish argument to ``(lat, lon)`` floats.

    Accepts:
        - a tuple/list ``(lat, lon)``
        - a dict with ``latitude`` / ``longitude`` (or ``lat`` / ``lon``)
        - any object with ``.latitude`` / ``.longitude`` attributes
    """
    if isinstance(place, (tuple, list)) and len(place) == 2:
        return float(place[0]), float(place[1])
    if isinstance(place, dict):
        if "latitude" in place and "longitude" in place:
            return float(place["latitude"]), float(place["longitude"])
        if "lat" in place and "lon" in place:
            return float(place["lat"]), float(place["lon"])
    lat = getattr(place, "latitude", None)
    lon = getattr(place, "longitude", None)
    if lat is not None and lon is not None:
        return float(lat), float(lon)
    raise ValueError(f"Cannot resolve lat/lon from place={place!r}")


def get_named_muhurats(date, place) -> list[dict]:
    """Enumerate the 30 classical muhurats covering one ahoratra.

    Args:
        date: A ``datetime.date`` (or ISO ``"YYYY-MM-DD"`` string)
            identifying the day for which to compute muhurats.
        place: Location to compute sunrise/sunset for; accepts a
            ``(lat, lon)`` tuple, a dict with latitude/longitude keys,
            or any object exposing ``.latitude`` / ``.longitude``.

    Returns:
        A list of 30 dicts ordered by start time, each carrying:
            ``name``: classical muhurat name (one of ``DAY_MUHURATS`` or
            ``NIGHT_MUHURATS``).
            ``start_jd`` / ``end_jd``: Julian-date bounds of the segment.
            ``is_day``: ``True`` for the 15 day muhurats, ``False`` for
            the 15 night muhurats.
    """
    # Lazy-import here so ``import muhurat_core.astrology.named_muhurats``
    # doesn't trigger swisseph at module import.
    from . import ephemeris

    lat, lon = _resolve_place(place)
    base_jd = _date_to_jd(date, lon)

    sunrise_jd = ephemeris.get_sunrise(base_jd, lat, lon)
    sunset_jd = ephemeris.get_sunset(base_jd, lat, lon)
    # Sunset must follow sunrise (mirrors Chaughadiya's wrap fix-up).
    if sunset_jd < sunrise_jd:
        sunset_jd += 1.0
    # Anchor next-day search from a few hours after sunset.
    next_sunrise_jd = ephemeris.get_sunrise(sunset_jd + 0.25, lat, lon)
    if next_sunrise_jd < sunset_jd:
        next_sunrise_jd += 1.0

    return muhurats_between(sunrise_jd, sunset_jd, next_sunrise_jd)


def muhurats_between(sunrise_jd: float, sunset_jd: float,
                     next_sunrise_jd: float) -> list[dict]:
    """The 30 muhurats of one ahoratra from sunrise/sunset the caller already
    has: day length / 15 from sunrise, night length / 15 from sunset.

    Pure arithmetic, no ephemeris, and unit-agnostic: julian days or POSIX
    seconds both work, and ``start_jd``/``end_jd`` come back in the unit
    passed in. A caller that has already cut its day at sunrise (the report
    pipeline does, in build_slots.py) passes those same instants, so every
    muhurat boundary lines up exactly with its own. Same return shape as
    ``get_named_muhurats``.
    """
    day_segment = (sunset_jd - sunrise_jd) / 15.0
    night_segment = (next_sunrise_jd - sunset_jd) / 15.0

    out: list[dict] = []
    for i, name in enumerate(DAY_MUHURATS):
        start = sunrise_jd + i * day_segment
        end = start + day_segment
        out.append({
            "name": name,
            "start_jd": start,
            "end_jd": end,
            "is_day": True,
        })
    for i, name in enumerate(NIGHT_MUHURATS):
        start = sunset_jd + i * night_segment
        end = start + night_segment
        out.append({
            "name": name,
            "start_jd": start,
            "end_jd": end,
            "is_day": False,
        })
    return out


def ahoratra_muhurats(sunrise, sunset, next_sunrise) -> list[dict]:
    """The 30 muhurats of one ahoratra, from timezone-aware datetimes.

    Each dict carries ``name``, ``index`` (1-15 within its half), ``is_day``,
    ``start``/``end`` (aware datetimes in ``sunrise``'s zone) and ``vara``:
    the English weekday of ``sunrise``'s local date. The vara runs sunrise to
    sunrise, so the night muhurats belong to the weekday whose day precedes
    them — the reading MC 6.54's weekday prohibitions need.
    """
    tz = sunrise.tzinfo
    vara = sunrise.strftime("%A")
    out = []
    for i, m in enumerate(muhurats_between(sunrise.timestamp(), sunset.timestamp(),
                                           next_sunrise.timestamp())):
        out.append({
            "name": m["name"],
            "index": i % 15 + 1,
            "is_day": m["is_day"],
            "start": datetime.fromtimestamp(m["start_jd"], tz),
            "end": datetime.fromtimestamp(m["end_jd"], tz),
            "vara": vara,
        })
    return out


__all__ = [
    "DAY_MUHURATS",
    "NIGHT_MUHURATS",
    "ahoratra_muhurats",
    "get_named_muhurats",
    "muhurats_between",
]
