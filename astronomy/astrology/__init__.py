# Plug the planet position cache (±1 minute reuse, in memory only) into
# ephemeris. ephemeris only exposes the hook; the cache stays in this package.
from . import ephemeris as _ephemeris, position_cache as _position_cache
_ephemeris.set_position_cache(_position_cache)
