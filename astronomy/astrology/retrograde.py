"""Retrogression (Vakri) interval calculations for Vedic astrology.

A planet is retrograde when its apparent geocentric motion along the
ecliptic is westward (speed < 0). Applies to Mangala/Mars, Budha/Mercury,
Guru/Jupiter, Shukra/Venus, Shani/Saturn. Sun and Moon never retrograde.
Rahu and Ketu are perpetually retrograde by convention (the lunar nodes'
mean/true motion is always westward) and are therefore excluded here
rather than reported as one interval spanning the whole window.

Public API:
    find_retrograde_intervals(start_jd, end_jd, planet_name, place) -> list[dict]
"""
from .combustion import planet_longitude_and_retrograde
from muhurat_core.generic.location import julian_to_local
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

RETROGRADE_PLANETS = ("Mars", "Mercury", "Jupiter", "Venus", "Saturn")


def find_retrograde_intervals(start_jd, end_jd, planet_name, place):
    """Return retrograde (Vakri) intervals for a planet over a window.

    Args:
        start_jd    (float): start Julian day (UT).
        end_jd      (float): end Julian day (UT), exclusive.
        planet_name (str):   one of "Mars", "Mercury", "Jupiter", "Venus",
                             "Saturn". Sun and Moon never retrograde; Rahu
                             and Ketu are perpetually retrograde by
                             convention and are not accepted here.
        place       (Place): location object (lat/lon for topo correction).

    Returns:
        list[dict]: each interval has the shape
            {
                "planet": str,
                "start_jd_utc": float,
                "end_jd_utc": float,
                "start_local_dt": datetime,    # tz-aware
                "end_local_dt": datetime,      # tz-aware
            }

    Notes:
        Coarse daily scan to find retrograde-entry days, then bisect to
        ~1-minute precision for exact entry/exit — the same pattern as
        find_combustion_intervals. Reuses
        combustion.planet_longitude_and_retrograde rather than
        duplicating the speed-sign logic.

        Intervals that straddle the window boundary are clamped to
        [start_jd, end_jd]: an interval already underway at start_jd is
        reported with start_jd_utc == start_jd, and an interval still
        active at end_jd is reported with end_jd_utc == end_jd.
    """
    if planet_name not in RETROGRADE_PLANETS:
        logger.error(
            "Retrograde: find_retrograde_intervals - %s does not retrograde "
            "(or is not supported: Sun/Moon never retrograde, Rahu/Ketu are "
            "perpetually retrograde and excluded)",
            planet_name,
        )
        return []

    latitude, longitude = place.ret_lat_long()
    tz_name = place.ret_timezone()

    def _is_retro(jd: float) -> bool:
        _, retro = planet_longitude_and_retrograde(jd, latitude, longitude, planet_name)
        return retro

    def _bisect_boundary(low_jd, high_jd, low_retro):
        """Bisect between low_jd (state=low_retro) and high_jd (state=not
        low_retro) to ~1-minute precision. Returns the boundary JD."""
        for _ in range(11):
            mid_jd = (low_jd + high_jd) / 2
            if _is_retro(mid_jd) == low_retro:
                low_jd = mid_jd
            else:
                high_jd = mid_jd
        return (low_jd + high_jd) / 2

    intervals = []
    step = 1.0  # day, coarse daily scan

    prev_jd = start_jd
    prev_retro = _is_retro(prev_jd)
    open_start_jd = prev_jd if prev_retro else None

    jd = prev_jd + step
    while jd <= end_jd:
        retro = _is_retro(jd)

        if retro and not prev_retro:
            open_start_jd = _bisect_boundary(prev_jd, jd, False)
        elif not retro and prev_retro:
            exit_jd = _bisect_boundary(prev_jd, jd, True)
            intervals.append({
                "planet": planet_name,
                "start_jd_utc": open_start_jd,
                "end_jd_utc": exit_jd,
                "start_local_dt": julian_to_local(open_start_jd, tz_name),
                "end_local_dt": julian_to_local(exit_jd, tz_name),
            })
            open_start_jd = None

        prev_jd, prev_retro = jd, retro
        jd += step

    # Ensure we evaluate exactly at end_jd (loop may overshoot by < step).
    if prev_jd < end_jd:
        retro = _is_retro(end_jd)
        if retro and not prev_retro:
            open_start_jd = _bisect_boundary(prev_jd, end_jd, False)
        elif not retro and prev_retro:
            exit_jd = _bisect_boundary(prev_jd, end_jd, True)
            intervals.append({
                "planet": planet_name,
                "start_jd_utc": open_start_jd,
                "end_jd_utc": exit_jd,
                "start_local_dt": julian_to_local(open_start_jd, tz_name),
                "end_local_dt": julian_to_local(exit_jd, tz_name),
            })
            open_start_jd = None
        prev_retro = retro

    if open_start_jd is not None:
        intervals.append({
            "planet": planet_name,
            "start_jd_utc": open_start_jd,
            "end_jd_utc": end_jd,
            "start_local_dt": julian_to_local(open_start_jd, tz_name),
            "end_local_dt": julian_to_local(end_jd, tz_name),
        })

    return intervals
