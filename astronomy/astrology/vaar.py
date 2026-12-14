"""
Class for Panchang component Vaar
 - Calculate Vara based on sunrise
 - Determine suitability

The weekday of a panchang day is the weekday of the LOCAL civil date that the
day's opening sunrise falls on. It is never read off the UT calendar date of
that instant: local sunrise precedes 00:00 UT everywhere with a UTC offset
larger than the local sunrise hour (all of India from roughly late March to
late September, and everything from Bangkok east year round), so a UT reading
returns the previous weekday for a correct sunrise. See local_civil_date().
"""
import datetime
from functools import lru_cache
from .ephemeris import get_sunrise
from muhurat_core.generic.location import (get_julian_day, julian_to_local,
                                           local_to_utc)
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

# One second, in days -- the unit Julian days are measured in.
_BOUNDARY_EPS = 1.0 / 86400.0


@lru_cache(maxsize=4096)
def _resolve_tz(latitude, longitude):
    """Timezone name for a coordinate, falling back to UTC.

    A LAST-RESORT fallback, and cached because of it. The timeline builder
    constructs one Vaar per time step, so resolving a zone inside Vaar puts a
    TimezoneFinder lookup on a hot loop. Callers that know the zone -- which is
    all of them on the panchang path, where it is resolved once per request --
    pass ``tz_name`` and never reach this. Rounding the key keeps coordinates a
    few metres apart on one cache entry; timezone boundaries are nowhere near
    that fine.

    Imported lazily: Place builds a TimezoneFinder, and vaar.py is imported by
    muhurat_core.astrology's eager __init__ well before a coordinate exists.
    """
    try:
        from muhurat_core.generic.place import Place
        return Place(latitude=latitude, longitude=longitude).ret_timezone() or 'UTC'
    except Exception:
        logger.warning(
            "Could not resolve timezone for (%s, %s), using UTC", latitude, longitude)
        return 'UTC'


def local_midnight_jd(local_date, tz_name):
    """Julian day of ``local_date`` 00:00 in ``tz_name``.

    The floor a sunrise search must start from. ``get_julian_day`` hands its
    components straight to ``swe.julday``, which is UT, so combining a naive
    local date with midnight anchors the search at 00:00 UT — local midnight
    only at Greenwich. ``swe.rise_trans`` returns the NEXT rise after its start
    instant, so anchoring at 00:00 UT steps over that day's sunrise wherever
    local sunrise precedes it and hands back the following day's.
    """
    return get_julian_day(
        local_to_utc(datetime.datetime.combine(local_date, datetime.time.min),
                     tz_name).replace(tzinfo=None))


class Vaar:

    days_of_week = [
        ("Monday",2),
        ("Tuesday",3),
        ("Wednesday",4),
        ("Thursday",5),
        ("Friday",6),
        ("Saturday",7),
        ("Sunday",1)]

    def __init__(self, jdate, latitude, longitude, sunrise_jd=None, tz_name=None):
        """The weekday governing the panchang day that contains ``jdate``.

        ``jdate`` is an instant as a UT Julian day. ``sunrise_jd`` is the day's
        already-known opening sunrise; pass it wherever the caller has one.
        Letting each Vaar recompute its own sunrise is what produced the
        sub-minute phantom weekday segment: an independent recomputation
        landing a hair either side of the timeline's own sunrise boundary
        flipped the rollback for that sliver alone.
        """
        if tz_name is None:
            tz_name = _resolve_tz(round(latitude, 4), round(longitude, 4))

        # The local civil date jdate falls on. Everything downstream is decided
        # in local terms, because "which day is this" is a local question.
        local_date = julian_to_local(jdate, tz_name).date()

        if sunrise_jd is None:
            sunrise_jd = get_sunrise(
                local_midnight_jd(local_date, tz_name), latitude, longitude)

        # Before that date's sunrise, the running panchang day is still the
        # previous one -- 04:00 on a Wednesday belongs to Tuesday's panchang.
        #
        # Compared with a one-second tolerance, because the two sides come from
        # two independent sunrise computations: the timeline's segment boundary
        # and the sunrise recomputed here. They agree to within float noise, and
        # an instant sitting exactly ON the boundary would otherwise flip on
        # which one rounded lower -- the sub-minute phantom weekday segment.
        # A genuine before-sunrise instant is minutes or hours out, never a
        # second, so the tolerance cannot swallow a real rollback.
        if jdate < sunrise_jd - _BOUNDARY_EPS:
            local_date = local_date - datetime.timedelta(days=1)

        weekday_index = local_date.weekday()
        self.vaar = Vaar.days_of_week [weekday_index][0]
        self.vaar_index = Vaar.days_of_week [weekday_index][1]
        self.local_date = local_date

    def get_var_num(self):
        # return vaar num
        return self.vaar_index

    def get_vaar(self):
        # return vaar name
        return self.vaar

    def get_local_date(self):
        """The local civil date whose sunrise opened this panchang day."""
        return self.local_date
