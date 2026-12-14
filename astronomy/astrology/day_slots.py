"""A panchang day's slots: when each five-limb combination holds.

A panchang day runs from one local sunrise to the next. Its slots are cut at
every tithi, nakshatra, yoga and karana transition; within a slot the five
limbs (vara is the sunrise's weekday), the masa and adhika flag are fixed.
The Sun's sign is read at the slot's middle, as build_slots.py always has: a
sankranti is not a cut.

Sunset is not a cut here. Whoever needs daylight cuts at the day's sunset
(build_slots.py does, for an event declaring va:DaypartCheck).

The computation is the one build_slots.py ran inline; it lives here so the
day store (muhurat_core/database/panchang_days.py) can write it once per place
and day for every caller.
"""
from __future__ import annotations

import datetime as dt

import pytz

from astronomy.astrology.transitions import graha_longitude
from astronomy.astrology.month import get_month_names
from astronomy.astrology.panchang import get_panchangs
from astronomy.astrology.tithi import Tithi
from astronomy.generic.location import get_julian_day
from astronomy.generic.place import Place

SIGNS = ['Mesha', 'Vrishabha', 'Mithuna', 'Karka', 'Simha', 'Kanya',
         'Tula', 'Vrishchika', 'Dhanu', 'Makara', 'Kumbha', 'Meena']


def sun_sign(lat, lon, when_utc) -> str:
    jd = get_julian_day(when_utc.astimezone(pytz.utc))
    return SIGNS[int(graha_longitude(jd, "Sun") // 30)]


def compute_days(lat, lon, tz, days):
    """Slots for consecutive panchang days.

    ``days`` is [(sunrise_utc, next_sunrise_utc), ...], tz-aware, in order and
    contiguous (one day's next sunrise is the next day's sunrise). One
    get_panchangs call covers them all. Returns a list per day of
    {start_utc, end_utc, vara, paksha, tithi, nakshatra, yoga, karana, masa,
    adhika_masa, sun_sign}.
    """
    if not days:
        return []
    zone = pytz.timezone(tz)
    place = Place(latitude=lat, longitude=lon)
    lo = days[0][0].astimezone(zone)
    hi = days[-1][1].astimezone(zone)
    # Padded both ways: get_panchangs stops each series at its own last
    # transition (build_slots.py pads two days for the same reason).
    segs = get_panchangs(lo - dt.timedelta(days=1), hi + dt.timedelta(days=2), place)

    def at(kind, t):
        for s in segs:
            if s['kind'] == kind and s['start_local_dt'] <= t < s['end_local_dt']:
                return s
        return None

    edges = sorted({s['start_local_dt'] for s in segs} | {s['end_local_dt'] for s in segs})
    # First pass: every slot and the instant (its middle) whose Sun and Moon
    # are read; the positions are then asked for once, in one batch.
    pending = []          # per day: [(a, b, vara, t, n, y, k, jd)]
    for rise, next_rise in days:
        a0, b0 = rise.astimezone(zone), next_rise.astimezone(zone)
        vara = a0.strftime('%A')
        bounds = [a0] + [e for e in edges if a0 < e < b0] + [b0]
        day = []
        for a, b in zip(bounds, bounds[1:]):
            if b <= a:
                continue
            mid = a + (b - a) / 2
            t, n, y, k = at('tithi', mid), at('nakshatra', mid), at('yoga', mid), at('karana', mid)
            if not (t and n and y and k):
                continue
            day.append((a, b, vara, t, n, y, k, get_julian_day(mid.astimezone(pytz.utc))))
        pending.append(day)
    sky = iter({"Moon": graha_longitude(r[-1], "Moon"), "Sun": graha_longitude(r[-1], "Sun")}
               for day in pending for r in day)
    out = []
    for day_rows in pending:
        day = []
        for a, b, vara, t, n, y, k, jd in day_rows:
            ma = get_month_names(place, jd)['amanta']
            pos = next(sky)
            moon, sun = pos["Moon"], pos["Sun"]
            day.append({
                "start_utc": a.astimezone(pytz.utc), "end_utc": b.astimezone(pytz.utc),
                "vara": vara, "paksha": Tithi(moon, sun).get_paksha(),
                "tithi": t['name'], "nakshatra": n['name'], "yoga": y['name'],
                "karana": k['name'], "masa": ma['month_name'],
                "adhika_masa": bool(ma.get('is_adhikmas')),
                "sun_sign": SIGNS[int(sun // 30)],
            })
        out.append(day)
    return out


__all__ = ["SIGNS", "compute_days", "sun_sign"]
