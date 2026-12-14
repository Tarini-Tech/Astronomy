"""The backend's single entry point to Swiss Ephemeris astronomy.

Everything in the backend that needs a planet position, lagna, a rise/set time
or an eclipse imports it from here (or from ``eclipse``), never from
``swisseph`` directly (Tests/test_swisseph_boundary.py enforces that).

Today these names come from the ``astronomy`` package
(https://github.com/purvapande/astronomy, AGPL-3.0), running in this process.
To move the computation into a separate service, replace these imports with a
client that exposes the same functions; no caller has to change.

Planets are passed by name: "Sun", "Moon", "Mars", "Mercury", "Jupiter",
"Venus", "Saturn", "Rahu".

Julian day conversion is not astronomy and is not re-exported here: use
``astronomy.generic.location.get_julian_day`` / ``julday`` / ``revjul``
(standard library, bit-identical to Swiss Ephemeris' julday/revjul).
"""
from astronomy.ephemeris import (  # noqa: F401  (re-exported)
    PLANET_IDS,
    calculate_lagna,
    get_eclipses,
    get_moonrise,
    get_moonset,
    get_planet_position,
    get_sunrise,
    get_sunset,
    planet_id,
    set_position_cache,
)
