"""Graha yuddha (planetary war).

A war is fought only between the five tara grahas (Mangala, Budha, Guru,
Shukra, Shani). Surya does not fight — a graha near the Sun is combust (see
combustion.py) — the Moon is exempt as a luminary, and the nodes have no disc.

THE ORB IS 1 DEGREE OF APPARENT SEPARATION, NOT OF ZODIACAL LONGITUDE. Two
grahas sharing an ecliptic longitude can stand degrees apart on the sky when
their ecliptic latitudes differ, and two a few degrees apart in longitude can
appear together. Comparing longitudes alone is the common error:

    "Planetary war, or Yuddha, happens when two of the starry Grahas are
     within one degree of apparent longitude with each other (not zodiacal
     longitude as is commonly thought). Grahas can be within one degree of
     apparent longitude and still be 5 degrees or so apart in zodiacal
     longitude."
        -- Ernst Wilhelm, "Planetary War", citing Varahamihira and the
           Surya Siddhanta

So both coordinates are required, and a position given without a latitude is
refused rather than assumed to be on the ecliptic.

WHO WINS IS NOT COMPUTED, AND FOR MUHURTA IT DOES NOT MATTER. A graha at war
is weakened by being at war; winning it does not restore the graha, and a
moment whose lagna lord is fighting is not one we would elect either way. So
both combatants are simply reported as at war.

The victory rules do exist -- Brihat Parashara Hora Shastra gives the win to
the graha further north and holds Shukra never defeated, and the Surya
Siddhanta lets an unusually bright graha win from the south. They are left
uncomputed deliberately, not overlooked; a natal reading that needs to know
which graha is pidita would have to add them.

War is settled ONCE, astronomically. Its effect is felt in every varga — a
divisional chart does not re-fight it.

Public API:
    angular_separation(lon1, lat1, lon2, lat2) -> degrees
    find_wars(positions)      -> list of {planets, separation}
    in_war(planet, positions) -> bool
    war_map(positions)        -> {planet: bool}
"""
from __future__ import annotations

import math
from itertools import combinations

# One degree of apparent separation.
WAR_ORB_DEGREES = 1.0

# The five tara grahas, the only combatants.
WAR_PLANETS = ("Mars", "Mercury", "Jupiter", "Venus", "Saturn")

def angular_separation(lon1, lat1, lon2, lat2):
    """Great-circle angle between two points on the celestial sphere, in degrees.

    Longitudes are ecliptic (0-360, wrapping), latitudes ecliptic (-90..90).
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians((lon2 - lon1 + 180.0) % 360.0 - 180.0)
    cos_sep = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos_sep))))


def _coords(name, value):
    """(longitude, latitude) from a (lon, lat) pair or a {'lon','lat'} mapping."""
    if isinstance(value, dict):
        lon, lat = value.get("lon"), value.get("lat")
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        lon, lat = value
    else:
        raise ValueError(
            f"{name}: graha yuddha needs an apparent position, not a longitude "
            "alone. Pass (longitude, latitude) -- two grahas can share a "
            "longitude and stand degrees apart on the sky."
        )
    if lon is None or lat is None:
        raise ValueError(f"{name}: both longitude and latitude are required.")
    return float(lon), float(lat)


def find_wars(positions):
    """Every pair of grahas at war.

    Args:
        positions: {planet name: (longitude, latitude)} or
            {planet name: {'lon': .., 'lat': ..}}. Bodies that cannot fight are
            ignored, so a whole chart's map can be passed in.

    Returns:
        list of {'planets': [name, name] sorted, 'separation': degrees},
        closest pair first.

    Raises:
        ValueError: if a combatant's position carries no latitude.
    """
    coords = {p: _coords(p, positions[p]) for p in WAR_PLANETS if p in positions}
    wars = []
    for a, b in combinations(sorted(coords), 2):
        (lon_a, lat_a), (lon_b, lat_b) = coords[a], coords[b]
        sep = angular_separation(lon_a, lat_a, lon_b, lat_b)
        if sep <= WAR_ORB_DEGREES:
            wars.append({"planets": [a, b], "separation": sep})
    return sorted(wars, key=lambda w: w["separation"])


def in_war(planet, positions) -> bool:
    """True if `planet` is a combatant in any war on this chart."""
    return any(planet in w["planets"] for w in find_wars(positions))


def war_map(positions):
    """{planet: bool} over every body supplied.

    False is the true answer for a graha in no war and for every body that
    cannot fight at all, so a caller never has to special-case the Sun.
    """
    fighting = {p for w in find_wars(positions) for p in w["planets"]}
    return {p: p in fighting for p in positions}
