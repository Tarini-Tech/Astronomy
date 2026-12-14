"""Sankranti: the instant the Sun enters a rashi.

A sankranti is the moment the Sun's sidereal (Lahiri) sign changes. The Sun's
position is geocentric, so the instant is the same everywhere; only its local
clock time and civil day depend on the place.

The sign is month.sun_sign -- the same test the adhik-maas check uses (a lunar
month with the Sun in one sign at both ends holds no sankranti). The search is
a binary search on it: the sign at ``lo`` holds, the next sign at ``hi``, and
the bracket is halved down to RESOLUTION; the instant is its midpoint.

The bracket: from 2000 to 2100 a solar month runs 29.445 (Dhanu) to 31.455
(Mithuna) days, so the next sankranti lies 29 to 32 days after the previous
one. Twelve halvings take those 3 days to 1.05 minutes, and the midpoint is
within 32 seconds of the ingress. Without a previous sankranti, the next one is
within 32 days of any instant, and that bracket is halved to the same
resolution (16 halvings).

The positions are exact: ``exact_positions`` takes the planet position cache
out for the search. The cache answers within +-1 minute of the asked instant,
and a bisection narrower than that would keep reading the same stored
position, leaving the result up to a minute out. The bypass is per thread
(per greenlet under gevent): other requests keep using the cache.

    next_sankranti(jd, previous=None)   the first sankranti after jd
    sankrantis_between(start_jd, end_jd, previous=None)
                                        every sankranti in [start, end)
"""
from contextlib import contextmanager

from .counting import RASHIS_SANSKRIT
from .month import sun_sign

AFTER_PREVIOUS = (29.0, 32.0)   # days from one sankranti to the next: the bracket
FIRST_WITHIN = 32.0             # days from any instant to the next sankranti
HALVINGS = 12
# The width of the chained bracket after HALVINGS: 3 days / 4096 = 1.05 min.
RESOLUTION = (AFTER_PREVIOUS[1] - AFTER_PREVIOUS[0]) / 2 ** HALVINGS

RASHIS = RASHIS_SANSKRIT          # Mesha .. Meena; rashi index 0 .. 11


def sankranti_name(rashi_index):
    """"Makara Sankranti" for 9."""
    return f"{RASHIS[rashi_index]} Sankranti"


@contextmanager
def exact_positions():
    """Swiss Ephemeris positions with the planet position cache taken out for
    the calling thread only (position_cache.bypass). Re-entrant.

    Until 2026-12-04 this unregistered the cache process-wide, so while a
    search ran every other thread's ordinary lookups were silently exact
    instead of cached, and a result could depend on what ran beside it."""
    from . import position_cache
    with position_cache.bypass():
        yield


def _entry(jd, rashi_index):
    return {
        "jd_utc": jd,
        "rashi_index": rashi_index,
        "rashi": RASHIS[rashi_index],
        "from_rashi": RASHIS[(rashi_index - 1) % 12],
        "name": sankranti_name(rashi_index),
    }


def _bisect(lo, hi, sign_lo=None):
    """(instant, rashi entered) of the first sign change in (lo, hi]. The Sun
    never moves backwards, so "still in lo's sign" is true and then false
    across the bracket, however many changes it holds."""
    sign_lo = sun_sign(lo)[0] if sign_lo is None else sign_lo
    entered = (sign_lo + 1) % 12
    if sun_sign(hi)[0] == sign_lo:
        raise RuntimeError(f"no sankranti between {lo} and {hi}")
    while hi - lo > RESOLUTION * (1 + 1e-9):
        mid = (lo + hi) / 2
        if sun_sign(mid)[0] == sign_lo:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, entered


def next_sankranti(jd_from, previous=None):
    """The first sankranti after ``jd_from`` (UT Julian day), searched between
    29 and 32 days after ``previous`` (the sankranti before it) when given,
    else within 32 days of ``jd_from``; within 32 seconds either way:
    {jd_utc, rashi_index, rashi, from_rashi, name}."""
    with exact_positions():
        if previous is None:
            jd, rashi_index = _bisect(jd_from, jd_from + FIRST_WITHIN)
        else:
            lo, hi = previous + AFTER_PREVIOUS[0], previous + AFTER_PREVIOUS[1]
            sign_lo = sun_sign(lo)[0]
            # lo must still be in the sign ``previous`` entered; otherwise
            # ``previous`` was not a sankranti and the bracket skipped one.
            if sun_sign(previous + 1.0)[0] != sign_lo:
                raise ValueError(f"{previous} is not a sankranti: the sign changes "
                                 f"within {AFTER_PREVIOUS[0]:g} days of it")
            jd, rashi_index = _bisect(lo, hi, sign_lo)
    return _entry(jd, rashi_index)


def sankrantis_between(start_jd, end_jd, previous=None):
    """Every sankranti in [start_jd, end_jd), in order (12 a year). Each after
    the first is bracketed from the one before; so is the first when
    ``previous``, the sankranti before ``start_jd``, is given."""
    found = []
    s = next_sankranti(start_jd, previous)
    while s["jd_utc"] < end_jd:
        found.append(s)
        s = next_sankranti(s["jd_utc"], previous=s["jd_utc"])
    return found
