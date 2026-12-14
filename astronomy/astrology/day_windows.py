"""The windows of one civil day at a place, defined once.

Every caller that needs a day's sunrise, sunset, muhurtas or a named moment
(pradosh, karva_puja, nishita, madhyahna, aparahna, kutapa, rohina) reads it from here, so
"aparahna" or "the 8th muhurta" means the same instant in a festival date, a
shraddha date and an eclipse check.

    day_bounds(day, lat, lon, tz)            (sunrise, sunset, next_sunrise) jd
    day_moonrise(day, lat, lon, tz)          the panchang day's moonrise jd, or None
    day_muhurtas(day, lat, lon, tz)          the 30 muhurtas (named_muhurats)
    moment_window(day, moment, lat, lon, tz) (start_jd, end_jd) of a moment, or
                                             None for a moonrise the day lacks

The day's sunrise is searched from the UTC instant the civil day begins
(transitions.local_midnight_jd): get_sunrise returns the NEXT rise after its
argument, so a later anchor (local noon, a naive midnight) returns the
following day's sunrise.

Muhurtas are named_muhurats.muhurats_between: day length / 15 from sunrise,
night length / 15 from sunset. The five parts of the day (pratah, sangava,
madhyahna, aparahna, sayahna) are three muhurtas each.
"""
import datetime as _dt

from .ephemeris import get_moonrise, get_sunrise, get_sunset
from .named_muhurats import muhurats_between
from .transitions import local_midnight_jd

PRADOSH_DAYS = 144 / 1440        # 6 ghatis (2 h 24 m) after sunset
KARVA_PUJA_NIGHT = 1 / 10        # 3 of the night's 30 ghatis after sunset

# moment -> (first, last) muhurta, 1-based within its half of the ahoratra.
_DAY_SPANS = {
    "madhyahna": (7, 9),         # 3rd fifth of the day
    "aparahna": (10, 12),        # 4th fifth of the day
    "kutapa": (8, 8),            # Abhijit, the 8th day muhurta
    "rohina": (9, 9),            # the muhurta after Kutapa
}
_NIGHT_SPANS = {
    "nishita": (8, 8),           # the 8th night muhurta, around midnight
}
MOMENTS = ("sunrise", "pradosh", "karva_puja", "moonrise", "purvahna") + tuple(_DAY_SPANS) + tuple(_NIGHT_SPANS)


def day_bounds(day, lat, lon, tz):
    """(sunrise, sunset, next_sunrise) of civil ``day`` at the place, UT jd."""
    sunrise = get_sunrise(local_midnight_jd(day, tz), lat, lon)
    if sunrise is None:
        raise RuntimeError(f"no sunrise on {day} at ({lat}, {lon})")
    sunset = get_sunset(sunrise, lat, lon)
    next_sunrise = get_sunrise(local_midnight_jd(day + _dt.timedelta(days=1), tz), lat, lon)
    return sunrise, sunset, next_sunrise


def day_moonrise(day, lat, lon, tz):
    """The first moonrise after the day's sunrise, if it comes before the next
    sunrise -- the moonrise of that panchang day, as panchang_core reports it
    (searching from sunrise, not midnight, so the previous night's moonrise is
    never picked up). About once a month a panchang day has none: None."""
    sunrise, _, next_sunrise = day_bounds(day, lat, lon, tz)
    moonrise = get_moonrise(sunrise, lat, lon)
    return moonrise if moonrise is not None and moonrise < next_sunrise else None


def day_muhurtas(day, lat, lon, tz):
    """The 30 muhurtas of ``day``: 15 day ones, then 15 night ones."""
    return muhurats_between(*day_bounds(day, lat, lon, tz))


def moment_window(day, moment, lat, lon, tz):
    """(start_jd, end_jd) of ``moment`` on civil ``day`` at the place.

    sunrise    the instant of sunrise (start == end)
    moonrise   the instant of the panchang day's moonrise (start == end);
               None on the day a month that has none (day_moonrise)
    pradosh    sunset to sunset + 6 ghatis (2 h 24 m)
    karva_puja sunset to sunset + a tenth of the night (sunset to next
               sunrise): the Karva Chauth puja muhurat. Drik Panchang's
               windows fit it to the minute (New Delhi 2024-2026, London
               2026: 74 to 85 minutes); a fixed length does not
    purvahna   sunrise to midday, the forenoon of the two-fold day (drik's
               Akshaya Tritiya puja window)
    madhyahna  day muhurtas 7-9;  aparahna  day muhurtas 10-12
    kutapa     day muhurta 8;     rohina    day muhurta 9
    nishita    night muhurta 8
    """
    if moment not in MOMENTS:
        raise ValueError(f"unknown moment {moment!r}")
    if moment == "moonrise":
        moonrise = day_moonrise(day, lat, lon, tz)
        return None if moonrise is None else (moonrise, moonrise)
    sunrise, sunset, next_sunrise = day_bounds(day, lat, lon, tz)
    if moment == "sunrise":
        return sunrise, sunrise
    if moment == "pradosh":
        return sunset, sunset + PRADOSH_DAYS
    if moment == "karva_puja":
        return sunset, sunset + (next_sunrise - sunset) * KARVA_PUJA_NIGHT
    if moment == "purvahna":
        return sunrise, (sunrise + sunset) / 2
    muhurtas = muhurats_between(sunrise, sunset, next_sunrise)
    if moment in _DAY_SPANS:
        first, last = _DAY_SPANS[moment]
        offset = 0
    else:
        first, last = _NIGHT_SPANS[moment]
        offset = 15
    return muhurtas[offset + first - 1]["start_jd"], muhurtas[offset + last - 1]["end_jd"]
