"""Combustion (Moudyami/Astangata) calculations for Vedic astrology.

A planet is combust when it falls within a certain angular distance of the Sun,
causing it to lose the ability to produce its full significations. Orbs are from
Brihat Parashara Hora Shastra (BPHS).

Public API:
    is_combust(planet_name, sun_abs_degree, planet_abs_degree, is_retrograde) -> bool
    get_combustion_status(planet_name, julian_date, latitude, longitude) -> dict
    find_combustion_exit(planet_name, start_jd, latitude, longitude, max_days) -> float | None

Combustion is a comparison of two longitudes. Every position here comes from
ephemeris.get_planet_position, so this module never calls Swiss Ephemeris
itself and a position cache in front of get_planet_position serves it too.
"""
from .ephemeris import get_planet_position
from muhurat_core.generic.location import julian_to_local
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

# Combustion orbs (degrees) per BPHS, keyed as (direct_orb, retrograde_orb).
# Sun, Rahu, and Ketu are absent — they are not subject to combustion.
COMBUSTION_ORBS = {
    "Moon":    (12.0, 12.0),  # Moon has no retrograde
    "Mars":    (17.0, 17.0),
    "Mercury": (14.0, 12.0),
    "Jupiter": (11.0, 11.0),
    "Venus":   (10.0,  8.0),
    "Saturn":  (15.0, 15.0),
}


def _angular_distance(long1: float, long2: float) -> float:
    """Shortest arc between two ecliptic longitudes (result is 0–180°)."""
    diff = abs(long1 - long2) % 360
    return min(diff, 360.0 - diff)


def planet_longitude_and_retrograde(jd: float, latitude: float, longitude: float, planet: str):
    """Returns (longitude_degrees, is_retrograde) for a named planet at the given JD.

    Public (unprefixed) so other modules — e.g. retrograde.py — can reuse the
    speed-sign logic without duplicating it.
    """
    # Longitude speed is deg/day; negative means retrograde.
    planet_long, speed = get_planet_position(jd, latitude, longitude, planet, mode="both")
    return planet_long, speed < 0


def _combustion_at(planet_name: str, jd: float, latitude: float, longitude: float):
    """Returns (is_combust, angular_distance, orb, is_retrograde) at a given JD.

    Looks up the Sun and the planet, then compares them. The one place in this
    module that asks for positions.
    """
    sun_long = get_planet_position(jd, latitude, longitude, "Sun")
    planet_long, retro = planet_longitude_and_retrograde(jd, latitude, longitude, planet_name)
    orb = COMBUSTION_ORBS[planet_name][1 if retro else 0]
    dist = _angular_distance(sun_long, planet_long)
    return dist < orb, dist, orb, retro


def is_combust(
    planet_name: str,
    sun_abs_degree: float,
    planet_abs_degree: float,
    is_retrograde: bool = False,
) -> bool:
    """Return True if the planet is combust based on Vedic (BPHS) combustion orbs.

    Args:
        planet_name: One of Moon, Mars, Mercury, Jupiter, Venus, Saturn.
        sun_abs_degree: Sun's sidereal ecliptic longitude (0–360°).
        planet_abs_degree: Planet's sidereal ecliptic longitude (0–360°).
        is_retrograde: Whether the planet is in retrograde motion.

    Returns:
        True if the planet is within its combustion orb of the Sun.
        Always False for Sun, Rahu, Ketu, or any unrecognised name.
    """
    orbs = COMBUSTION_ORBS.get(planet_name)
    if orbs is None:
        return False
    orb = orbs[1] if is_retrograde else orbs[0]
    return _angular_distance(sun_abs_degree, planet_abs_degree) < orb


def get_combustion_status(
    planet_name: str,
    julian_date: float,
    latitude: float,
    longitude: float,
) -> dict:
    """Return the combustion status of a planet at a given moment and location.

    Args:
        planet_name: Planet name (Moon, Mars, Mercury, Jupiter, Venus, Saturn).
        julian_date: Julian date (UT).
        latitude: Geographic latitude (degrees).
        longitude: Geographic longitude (degrees).

    Returns:
        dict with keys:
            is_combust (bool)
            angular_distance (float | None): degrees from Sun
            orb (float | None): applicable combustion threshold
            is_retrograde (bool | None)
            exit_jd (float | None): JD when combustion ends, or None
    """
    if planet_name not in COMBUSTION_ORBS:
        logger.error("Combustion: get_combustion_status - %s is not subject to combustion", planet_name)
        return {
            "is_combust": False,
            "angular_distance": None,
            "orb": None,
            "is_retrograde": None,
            "exit_jd": None,
        }

    combust, dist, orb, retro = _combustion_at(planet_name, julian_date, latitude, longitude)

    exit_jd = None
    if combust:
        exit_jd = find_combustion_exit(planet_name, julian_date, latitude, longitude)

    return {
        "is_combust": combust,
        "angular_distance": round(dist, 4),
        "orb": orb,
        "is_retrograde": retro,
        "exit_jd": exit_jd,
    }


def find_combustion_exit(
    planet_name: str,
    start_jd: float,
    latitude: float,
    longitude: float,
    max_days: int = 365,
) -> float | None:
    """Find the Julian date when a currently-combust planet exits combustion.

    Uses a forward coarse scan with an adaptive step, followed by binary search
    to ~1-minute precision — the same pattern used in transitions.py.

    Args:
        planet_name: Planet name (Moon, Mars, Mercury, Jupiter, Venus, Saturn).
        start_jd: Julian date to search from (planet is expected to be combust here).
        latitude: Geographic latitude (degrees).
        longitude: Geographic longitude (degrees).
        max_days: Maximum days to search ahead (default 365).

    Returns:
        Julian date (UT) when the planet exits combustion, or None if the planet
        is not currently combust or no exit is found within max_days.
    """
    if planet_name not in COMBUSTION_ORBS:
        logger.error("Combustion: find_combustion_exit - %s is not subject to combustion", planet_name)
        return None

    def _check(jd: float):
        """Returns (is_combust, angular_distance) at a given JD."""
        combust, dist, _, _ = _combustion_at(planet_name, jd, latitude, longitude)
        return combust, dist

    # Verify the planet is combust at start_jd.
    combust_now, dist_now = _check(start_jd)
    if not combust_now:
        logger.warning(
            "Combustion: find_combustion_exit - %s is not combust at start_jd "
            "(angular distance %.2f°)",
            planet_name, dist_now,
        )
        return None

    # Coarse forward scan with an adaptive step to locate the exit interval.
    # Step grows up to 7 days to handle slow planets (e.g. Saturn combust for months).
    step = 1.0  # days
    current_jd = start_jd
    end_jd = start_jd + max_days
    low_jd = start_jd
    high_jd = None

    while current_jd < end_jd:
        next_jd = min(current_jd + step, end_jd)
        still_combust, _ = _check(next_jd)
        if not still_combust:
            high_jd = next_jd
            break
        low_jd = next_jd
        current_jd = next_jd
        step = min(step * 1.5, 7.0)  # grow step, cap at 7 days

    if high_jd is None:
        logger.warning(
            "Combustion: find_combustion_exit - %s remains combust beyond %d days",
            planet_name, max_days,
        )
        return None

    # Binary search between low_jd (combust) and high_jd (free) for exact exit.
    # 12 iterations over a ≤7-day window yields ~2.5-minute precision.
    for _ in range(12):
        mid_jd = (low_jd + high_jd) / 2
        still_combust, _ = _check(mid_jd)
        if still_combust:
            low_jd = mid_jd
        else:
            high_jd = mid_jd

    return (low_jd + high_jd) / 2


# ---------------------------------------------------------------------------
# Placeholder — to be hand-implemented against classical Vedic texts.
# See TODOs.md (repo root). Calling this raises NotImplementedError.
# Signature is FROZEN — orchestrator call sites depend on it.
# ---------------------------------------------------------------------------


def find_combustion_intervals(start_jd, end_jd, planet_name, place):
    """Return combustion (Moudyami / Astangata) intervals for a planet.

    Used by the muhurat orchestrator's date-candidate exclusion stage: a
    combust planet that is karaka for the activity makes the slot
    inauspicious.

    Args:
        start_jd    (float): start Julian day (UT).
        end_jd      (float): end Julian day (UT), exclusive.
        planet_name (str):   one of "Moon", "Mars", "Mercury", "Jupiter",
                             "Venus", "Saturn".
        place       (Place): location object (lat/lon for topo correction).

    Returns:
        list[dict]: each interval has the shape
            {
                "planet": str,
                "start_jd_utc": float,
                "end_jd_utc": float,
                "start_local_dt": datetime,    # tz-aware
                "end_local_dt": datetime,      # tz-aware
                "is_retrograde_at_entry": bool,
                "orb_deg_used": float,         # BPHS orb applied
            }

    Notes for hand-implementation:
        Build on the existing is_combust(...) and find_combustion_exit(...).
        Coarse daily scan to find combustion-entry days, bisect for exact
        entry/exit. Skip Sun, Rahu, Ketu (not subject to combustion).

        Intervals that straddle the window boundary are clamped to
        [start_jd, end_jd]: an interval already underway at start_jd is
        reported with start_jd_utc == start_jd (no bisection for the true
        entry, which lies before the window), and an interval still active
        at end_jd is reported with end_jd_utc == end_jd (no bisection for
        the true exit, which lies after the window).
    """
    if planet_name not in COMBUSTION_ORBS:
        logger.error(
            "Combustion: find_combustion_intervals - %s is not subject to combustion",
            planet_name,
        )
        return []

    latitude, longitude = place.ret_lat_long()
    tz_name = place.ret_timezone()

    def _status(jd: float):
        """Returns (is_combust, is_retrograde, orb) at a given JD."""
        combust, _, orb, retro = _combustion_at(planet_name, jd, latitude, longitude)
        return combust, retro, orb

    def _bisect_boundary(low_jd, high_jd, low_combust):
        """Bisect between low_jd (state=low_combust) and high_jd (state=not
        low_combust) to ~1-minute precision. Returns the boundary JD."""
        # ~1 minute precision: 1 day / 2^n <= 1/1440  =>  n >= log2(1440) ~ 10.5
        for _ in range(11):
            mid_jd = (low_jd + high_jd) / 2
            mid_combust, _, _ = _status(mid_jd)
            if mid_combust == low_combust:
                low_jd = mid_jd
            else:
                high_jd = mid_jd
        return (low_jd + high_jd) / 2

    intervals = []
    step = 1.0  # day, coarse daily scan

    prev_jd = start_jd
    prev_combust, prev_retro, prev_orb = _status(prev_jd)

    open_start_jd = prev_jd if prev_combust else None
    open_retro = prev_retro if prev_combust else None
    open_orb = prev_orb if prev_combust else None

    jd = prev_jd + step
    while jd <= end_jd:
        combust, retro, orb = _status(jd)

        if combust and not prev_combust:
            # Entry somewhere in (prev_jd, jd]; bisect for the exact moment.
            entry_jd = _bisect_boundary(prev_jd, jd, False)
            open_start_jd = entry_jd
            open_retro = retro
            open_orb = orb

        elif not combust and prev_combust:
            # Exit somewhere in (prev_jd, jd]; bisect for the exact moment.
            exit_jd = _bisect_boundary(prev_jd, jd, True)
            intervals.append({
                "planet": planet_name,
                "start_jd_utc": open_start_jd,
                "end_jd_utc": exit_jd,
                "start_local_dt": julian_to_local(open_start_jd, tz_name),
                "end_local_dt": julian_to_local(exit_jd, tz_name),
                "is_retrograde_at_entry": open_retro,
                "orb_deg_used": open_orb,
            })
            open_start_jd = None
            open_retro = None
            open_orb = None

        prev_jd, prev_combust = jd, combust
        jd += step

    # Ensure we evaluate exactly at end_jd (loop may overshoot by < step).
    if prev_jd < end_jd:
        combust, retro, orb = _status(end_jd)
        if combust and not prev_combust:
            entry_jd = _bisect_boundary(prev_jd, end_jd, False)
            open_start_jd = entry_jd
            open_retro = retro
            open_orb = orb
        elif not combust and prev_combust:
            exit_jd = _bisect_boundary(prev_jd, end_jd, True)
            intervals.append({
                "planet": planet_name,
                "start_jd_utc": open_start_jd,
                "end_jd_utc": exit_jd,
                "start_local_dt": julian_to_local(open_start_jd, tz_name),
                "end_local_dt": julian_to_local(exit_jd, tz_name),
                "is_retrograde_at_entry": open_retro,
                "orb_deg_used": open_orb,
            })
            open_start_jd = None
        prev_combust = combust

    # An interval still open at end_jd is clamped to the window boundary.
    if open_start_jd is not None:
        intervals.append({
            "planet": planet_name,
            "start_jd_utc": open_start_jd,
            "end_jd_utc": end_jd,
            "start_local_dt": julian_to_local(open_start_jd, tz_name),
            "end_local_dt": julian_to_local(end_jd, tz_name),
            "is_retrograde_at_entry": open_retro,
            "orb_deg_used": open_orb,
        })

    return intervals
    

# A combustion lasts up to about seventy days (Venus near superior
# conjunction), so a window padded this much on each side always holds the
# true entry and exit of any combustion near the range.
_SPAN_PAD_DAYS = 120.0


def combustion_spans(start_jd, end_jd, planet_name, place):
    """[(entry_jd, exit_jd), ...] of every combustion near [start_jd, end_jd),
    searched over a window padded by _SPAN_PAD_DAYS (UT Julian days). An entry
    or exit that falls on the padded window's own boundary is not a real one
    and is reported as None."""
    lo, hi = start_jd - _SPAN_PAD_DAYS, end_jd + _SPAN_PAD_DAYS
    return [(iv["start_jd_utc"] if iv["start_jd_utc"] > lo else None,
             iv["end_jd_utc"] if iv["end_jd_utc"] < hi else None)
            for iv in find_combustion_intervals(lo, hi, planet_name, place)]


def days_around_combustion(spans, jd):
    """(days since the last combustion ended, days until the next begins) at
    ``jd``, from combustion_spans(); None for one that is not known, and
    (None, None) while the planet is combust: it is neither just risen nor
    about to set then, it is combust."""
    since = until = None
    for a, b in spans:
        if (a is None or a <= jd) and (b is None or jd < b):
            return None, None
        if b is not None and b <= jd:
            since = jd - b if since is None else min(since, jd - b)
        if a is not None and a > jd:
            until = a - jd if until is None else min(until, a - jd)
    return since, until
