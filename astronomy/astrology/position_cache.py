"""Planet position cache: reuse a position computed within ±1 minute.

``muhurat_core/astrology/__init__.py`` registers this module with
``ephemeris.set_position_cache``, so ``ephemeris.get_planet_position`` asks it
before calling Swiss Ephemeris. ``ephemeris`` never imports this module. A
position held whose time is within ``REUSE_WINDOW_DAYS`` of the requested
Julian day is returned instead of computing a new one.

Positions are geocentric (``get_planet_position`` never sets
``FLG_TOPOCTR``), so the key is ``(planet, jd)`` with no location.

Why ±1 minute: re-running ``calculate_panchang_transitions``' search through
this rule over 2026 kept every Moon pada, nakshatra and tithi transition
within 1.4 min of the true time (the search alone: 0.46 min). ±2 min put
15-16 of 270 pada transitions more than 2 min out.

In memory only, per process. Grouped by UTC-noon Julian day ("block"), least
recently used blocks evicted past ``MAX_BLOCKS``.

There is no database layer any more (2026-11-28). It used to back this cache
with the ``planet_position`` table: a day block (~210 rows) read on first
touch, new positions inserted and ``last_used_at`` refreshed on app-context
teardown. That table was slower than the calculation it saved. A Sun or Moon
position from Swiss Ephemeris costs 10-17 microseconds; a block read cost
8.25 ms mean in Postgres plus the network round trip (22,139 block reads,
4.6M rows returned in 16 days), and the teardown write-backs (INSERT ... ON
CONFLICT, UPDATE last_used_at) averaged 1.5-35 s, peaking near 100 s, while
holding a pooled connection. The ``PlanetPosition`` model and table are kept
(no migration); nothing reads or writes them, and ``purge_unused`` (weekly
cleanup, maintenance scope ``planet_position``) drains the rows left behind:
none is refreshed now, so all are past the 24-hour cutoff within a day.

Public API:
    lookup(planet, jd) -> (longitude, latitude, speed) | None
    store(planet, jd, values) -> None
    purge_unused(max_age_hours=24, session=None, dry_run=False) -> dict
    clear() -> None
    bypass() -> context manager; bypassed() -> bool
"""
import bisect
import math
import threading
from collections import OrderedDict
from contextlib import contextmanager

from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

REUSE_WINDOW_DAYS = 1 / 1440   # ±1 minute
MAX_BLOCKS = 4000              # about 11 years of days per process

_lock = threading.RLock()
# block -> {planet: ([jd, ...] sorted, [(longitude, latitude, speed), ...])}
_blocks = OrderedDict()

# Per-thread (per-greenlet under gevent's monkey-patching) bypass depth, set by
# bypass(). While it is above 0 this thread neither reads nor stores; every
# other thread keeps using the cache as usual.
_bypass = threading.local()


def bypassed():
    """True while the calling thread is inside bypass()."""
    return getattr(_bypass, "depth", 0) > 0


@contextmanager
def bypass():
    """Exact Swiss Ephemeris positions for the calling thread only: lookup()
    misses and store() keeps nothing until the outermost block exits.
    Re-entrant. sankranti.exact_positions() is the public name for this."""
    _bypass.depth = getattr(_bypass, "depth", 0) + 1
    try:
        yield
    finally:
        _bypass.depth -= 1


def _block(jd):
    return math.floor(jd)


def _blocks_near(jd):
    """Blocks a position within the reuse window of ``jd`` can live in."""
    return {_block(jd - REUSE_WINDOW_DAYS), _block(jd + REUSE_WINDOW_DAYS)}


def lookup(planet, jd):
    """Return the held (longitude, latitude, speed) nearest ``jd`` if it is
    within ±``REUSE_WINDOW_DAYS``, else None (always None inside bypass())."""
    if bypassed():
        return None
    best_gap, best = None, None
    with _lock:
        for block in _blocks_near(jd):
            entry = _blocks.get(block)
            if entry is None:
                continue
            _blocks.move_to_end(block)
            series = entry.get(planet)
            if series is None:
                continue
            jds, values = series
            i = bisect.bisect_left(jds, jd)
            for k in (i - 1, i):
                if 0 <= k < len(jds):
                    gap = abs(jds[k] - jd)
                    if gap <= REUSE_WINDOW_DAYS and (best_gap is None or gap < best_gap):
                        best_gap, best = gap, values[k]
    return best


def _insert(planet, jd, values):
    block = _block(jd)
    entry = _blocks.get(block)
    if entry is None:
        entry = _blocks[block] = {}
        while len(_blocks) > MAX_BLOCKS:
            _blocks.popitem(last=False)
    else:
        _blocks.move_to_end(block)
    jds, values_list = entry.setdefault(planet, ([], []))
    i = bisect.bisect_left(jds, jd)
    if i < len(jds) and jds[i] == jd:
        return False
    jds.insert(i, jd)
    values_list.insert(i, values)
    return True


def store(planet, jd, values):
    """Remember a computed position (nothing inside bypass())."""
    if bypassed():
        return
    with _lock:
        _insert(planet, jd, values)


def clear():
    """Forget everything held in memory (tests; never needed in production)."""
    with _lock:
        _blocks.clear()


# ---------------------------------------------------------------------------
# planet_position table: drained, never read or written (see module docstring)
# ---------------------------------------------------------------------------

def _get_db():
    """Lazy import so this module works without a configured Flask app."""
    from muhurat_core.database.db_config import db, PlanetPosition
    return db, PlanetPosition


def purge_unused(max_age_hours=24, session=None, dry_run=False):
    """Delete ``planet_position`` rows whose ``last_used_at`` is more than
    ``max_age_hours`` old. Nothing refreshes ``last_used_at`` any more, so this
    empties the table of rows left from when it backed the cache.

    Run by the weekly cleanup (utils/cache_cleanup.py) and the maintenance
    scope ``planet_position``. Returns
    ``{"deleted": n}``, or ``{"would_delete": n}`` when ``dry_run``.
    """
    import datetime as _dt
    db, PlanetPosition = _get_db()
    session = session or db.session
    cutoff = (_dt.datetime.now(_dt.timezone.utc)
              - _dt.timedelta(hours=max_age_hours))
    query = session.query(PlanetPosition).filter(PlanetPosition.last_used_at < cutoff)
    if dry_run:
        return {"would_delete": query.count(), "cutoff_utc": cutoff.isoformat()}
    deleted = query.delete(synchronize_session=False)
    session.commit()
    logger.info("position_cache: purged %d planet_position rows unused since %s",
                deleted, cutoff.isoformat())
    return {"deleted": deleted, "cutoff_utc": cutoff.isoformat()}
