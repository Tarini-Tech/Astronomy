# Import centralized logging
from astronomy.generic.logging_config import get_logger

logger = get_logger("muhurat")

class ChaughadiDict:
    """ Dictionary with Chaughadi for each weekday day+night"""
    chaughadiya_dict = {
        "sunday": {
            "day": ["Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg"],
            "night": ["Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh"]
        },
        "monday": {
            "day": ["Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit"],
            "night": ["Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal"]
        },
        "tuesday": {
            "day": ["Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog"],
            "night": ["Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal"]
        },
        "wednesday": {
            "day": ["Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh"],
            "night": ["Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg"]
        },
        "thursday": {
            "day": ["Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh"],
            "night": ["Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit"]
        },
        "friday": {
            "day": ["Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal"],
            "night": ["Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog"]
        },
        "saturday": {
            "day": ["Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal"],
            "night": ["Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh"]
        }
    }

    def get_chaughadi(self, vaara, index, day_or_night='day'):
        """
        Get the Chaughadiya for a given weekday, index (0-7), and time (day or night).

        Args:
            vaara (str): Weekday name (e.g., "Monday")
            index (int): Index from 0 to 7
            day_or_night (str): 'day' or 'night'

        Returns:
            str: Name of the Chaughadiya
        """
        vaara = vaara.strip().lower()
        if vaara not in self.chaughadiya_dict:
            logger.error(f"Invalid weekday name in Chaughadi lookup: {vaara}")
        if day_or_night not in ['day', 'night']:
            logger.error(f"Error in Chaughadi lookup: day_or_night (value: {day_or_night}) must be 'day' or 'night'")
        if not (0 <= index <= 7):
            logger.error(f"Error in Chaughadi lookup: Index {index} must be between 0 and 7")

        return self.chaughadiya_dict[vaara][day_or_night][index]

class PlanetDictionary:
    """ Dictionary with planet strengths and dignities"""
    planet_strength = {
        "Sun": {
            "Aries": {"dignity": "exalted", "degree": 10},
            "Taurus": {"dignity": "enemy"},  # Enemy of Venus (BPHS Ch. 4)
            "Gemini": {"dignity": "neutral"},
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "moolatrikona"},  # Own sign (strongest)
            "Virgo": {"dignity": "enemy"},  # Enemy of Mercury (BPHS Ch. 4)
            "Libra": {"dignity": "debilitated", "degree": 10},
            "Scorpio": {"dignity": "neutral"},
            "Sagittarius": {"dignity": "friend"},  # Friend of Jupiter
            "Capricorn": {"dignity": "enemy"},  # Enemy of Saturn
            "Aquarius": {"dignity": "enemy"},  # Enemy of Saturn
            "Pisces": {"dignity": "friend"}  # Friend of Jupiter
        },
        "Moon": {
            "Aries": {"dignity": "enemy"},  # Enemy of Mars (BPHS Ch. 4)
            "Taurus": {"dignity": "exalted", "degree": 3},
            "Gemini": {"dignity": "neutral"},
            "Cancer": {"dignity": "moolatrikona"},  # Own sign
            "Leo": {"dignity": "neutral"},
            "Virgo": {"dignity": "neutral"},
            "Libra": {"dignity": "neutral"},
            "Scorpio": {"dignity": "debilitated", "degree": 3},
            "Sagittarius": {"dignity": "friend"},  # Friend of Jupiter
            "Capricorn": {"dignity": "neutral"},
            "Aquarius": {"dignity": "neutral"},
            "Pisces": {"dignity": "friend"}  # Friend of Jupiter
        },
        "Mars": {
            "Aries": {"dignity": "moolatrikona"},  # Own sign
            "Taurus": {"dignity": "enemy"},  # Enemy of Venus
            "Gemini": {"dignity": "neutral"},
            "Cancer": {"dignity": "debilitated", "degree": 28},
            "Leo": {"dignity": "friend"},  # Friend of Sun
            "Virgo": {"dignity": "enemy"},  # Enemy of Mercury
            "Libra": {"dignity": "neutral"},
            "Scorpio": {"dignity": "moolatrikona"},  # Own sign
            "Sagittarius": {"dignity": "friend"},  # Friend of Jupiter
            "Capricorn": {"dignity": "exalted", "degree": 28},
            "Aquarius": {"dignity": "neutral"},
            "Pisces": {"dignity": "neutral"}
        },
        "Mercury": {
            "Aries": {"dignity": "neutral"},
            "Taurus": {"dignity": "friend"},  # Friend of Venus
            "Gemini": {"dignity": "moolatrikona"},  # Own sign
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "neutral"},
            "Virgo": {"dignity": "exalted", "degree": 15},  # Also Moolatrikona
            "Libra": {"dignity": "friend"},  # Friend of Venus
            "Scorpio": {"dignity": "neutral"},
            "Sagittarius": {"dignity": "neutral"},
            "Capricorn": {"dignity": "friend"},  # Friend of Saturn
            "Aquarius": {"dignity": "friend"},  # Friend of Saturn
            "Pisces": {"dignity": "debilitated", "degree": 15}
        },
        "Jupiter": {
            "Aries": {"dignity": "friend"},  # Friend of Sun/Mars
            "Taurus": {"dignity": "neutral"},
            "Gemini": {"dignity": "neutral"},
            "Cancer": {"dignity": "exalted", "degree": 5},
            "Leo": {"dignity": "friend"},  # Friend of Sun
            "Virgo": {"dignity": "neutral"},
            "Libra": {"dignity": "neutral"},
            "Scorpio": {"dignity": "neutral"},
            "Sagittarius": {"dignity": "moolatrikona"},  # Own sign
            "Capricorn": {"dignity": "debilitated", "degree": 5},
            "Aquarius": {"dignity": "neutral"},
            "Pisces": {"dignity": "moolatrikona"}  # Own sign
        },
        "Venus": {
            "Aries": {"dignity": "neutral"},
            "Taurus": {"dignity": "moolatrikona"},  # Own sign
            "Gemini": {"dignity": "friend"},  # Friend of Mercury
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "neutral"},
            "Virgo": {"dignity": "debilitated", "degree": 27},
            "Libra": {"dignity": "moolatrikona"},  # Own sign
            "Scorpio": {"dignity": "enemy"},  # Enemy of Mars
            "Sagittarius": {"dignity": "neutral"},
            "Capricorn": {"dignity": "friend"},  # Friend of Saturn
            "Aquarius": {"dignity": "friend"},  # Friend of Saturn
            "Pisces": {"dignity": "exalted", "degree": 27}
        },
        "Saturn": {
            "Aries": {"dignity": "debilitated", "degree": 20},
            "Taurus": {"dignity": "neutral"},
            "Gemini": {"dignity": "friend"},  # Friend of Mercury
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "enemy"},  # Enemy of Sun
            "Virgo": {"dignity": "friend"},  # Friend of Mercury
            "Libra": {"dignity": "exalted", "degree": 20},
            "Scorpio": {"dignity": "neutral"},
            "Sagittarius": {"dignity": "enemy"},  # Enemy of Jupiter
            "Capricorn": {"dignity": "moolatrikona"},  # Own sign
            "Aquarius": {"dignity": "moolatrikona"},  # Own sign
            "Pisces": {"dignity": "neutral"}
        },
        "Rahu": {  # Follows Saturn's friendships (BPHS Ch. 4)
            "Aries": {"dignity": "enemy"},  # Enemy of Sun (like Saturn)
            "Taurus": {"dignity": "neutral"},
            "Gemini": {"dignity": "friend"},  # Friend of Mercury
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "enemy"},  # Enemy of Sun
            "Virgo": {"dignity": "friend"},  # Friend of Mercury
            "Libra": {"dignity": "neutral"},
            "Scorpio": {"dignity": "neutral"},
            "Sagittarius": {"dignity": "enemy"},  # Enemy of Jupiter
            "Capricorn": {"dignity": "friend"},  # Friend of Saturn
            "Aquarius": {"dignity": "friend"},  # Friend of Saturn
            "Pisces": {"dignity": "neutral"}
        },
        "Ketu": {  # Follows Mars' friendships (BPHS Ch. 4)
            "Aries": {"dignity": "friend"},  # Friend of Mars
            "Taurus": {"dignity": "enemy"},  # Enemy of Venus
            "Gemini": {"dignity": "neutral"},
            "Cancer": {"dignity": "neutral"},
            "Leo": {"dignity": "friend"},  # Friend of Sun
            "Virgo": {"dignity": "enemy"},  # Enemy of Mercury
            "Libra": {"dignity": "neutral"},
            "Scorpio": {"dignity": "friend"},  # Friend of Mars
            "Sagittarius": {"dignity": "friend"},  # Friend of Jupiter
            "Capricorn": {"dignity": "neutral"},
            "Aquarius": {"dignity": "neutral"},
            "Pisces": {"dignity": "neutral"}
        }
    }
    def get_dignity(self,planet,sign):
        """
        return planet's dignity based on the sign in which it is placed

        Args:
            planet (str): Planet name (e.g., "Sun", "Moon", "Jupiter")
            sign (str): Sign in which the planet is placed (e.g. "Aries")

        Returns:
            str: Strength of the planet
        """
        return self.planet_strength[planet][sign]['dignity']


# ---------------------------------------------------------------------------
# Swakshetra (own sign), exaltation and debilitation — BPHS Ch. 4.
#
# These mirror ontology/abox/graha.ttl exactly: va:hasOwnSign,
# va:hasExaltationSign, va:hasDebilitationSign. The graph is the authority and
# Tests/test_dignity_graph_sync.py fails if the two ever drift, because a
# va:DignityCondition (Ruchaka, Hamsa, Neechabhanga, ...) is answered from the
# chart and would otherwise judge a yoga on facts the graph never asserted.
#
# Own-sign is a SEPARATE question from the `dignity` string, and cannot be
# derived from it:
#   * moolatrikona IS an own sign — the strongest stretch of one — so every
#     moolatrikona placement is also swakshetra, but not the reverse.
#   * Mercury in Virgo owns AND is exalted; `dignity` can only report one, and
#     reports 'exalted'.
#   * Rahu in Aquarius and Ketu in Scorpio own their sign, but `dignity`
#     reports 'friend'.
# Sun, Moon, Rahu and Ketu own one sign each; the other five own two.
# ---------------------------------------------------------------------------

OWN_SIGNS = {
    "Sun":     ("Leo",),
    "Moon":    ("Cancer",),
    "Mars":    ("Aries", "Scorpio"),
    "Mercury": ("Gemini", "Virgo"),
    "Jupiter": ("Sagittarius", "Pisces"),
    "Venus":   ("Taurus", "Libra"),
    "Saturn":  ("Capricorn", "Aquarius"),
    "Rahu":    ("Aquarius",),
    "Ketu":    ("Scorpio",),
}

# Rahu and Ketu carry no exaltation or debilitation in the graph, so they are
# absent here rather than given a disputed sign.
EXALTATION_SIGNS = {
    "Sun": "Aries", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Virgo",
    "Jupiter": "Cancer", "Venus": "Pisces", "Saturn": "Libra",
}

DEBILITATION_SIGNS = {
    "Sun": "Libra", "Moon": "Scorpio", "Mars": "Cancer", "Mercury": "Pisces",
    "Jupiter": "Capricorn", "Venus": "Virgo", "Saturn": "Aries",
}


# Rahu and Ketu are SECONDARY (co-)lords of Kumbha and Vrishchika. Lordship --
# a bhava lord, a dispositor, a lagna lord -- takes the PRIMARY lord only:
# Shani for Kumbha, Mangala for Vrishchika. The nodes never hold a house.
#
# This is a different question from ownership for DIGNITY, which OWN_SIGNS
# above answers and which the nodes do satisfy: Rahu in Kumbha sits in a sign
# it owns. Both facts are true at once, and conflating them made an Aquarius
# lagna inherit Rahu's strength instead of Saturn's.
#
# The graph asserts va:hasOwnSign for the nodes alongside the classical owners
# and has no term distinguishing primary from secondary lordship, so the
# distinction lives here for now.
SECONDARY_LORDS = ("Rahu", "Ketu")


def primary_lord(sign):
    """The one graha that lords `sign`, excluding the secondary node co-lords.

    Returns None for an unknown sign.
    """
    for planet, signs in OWN_SIGNS.items():
        if sign in signs and planet not in SECONDARY_LORDS:
            return planet
    return None


def owns_sign(planet, sign):
    """True if `planet` owns `sign` (swakshetra), moolatrikona included.

    Args:
        planet (str): English graha name, e.g. "Mars".
        sign (str):   English rashi name, e.g. "Scorpio".

    Returns:
        bool: False for an unknown planet or sign rather than raising —
            callers ask this of every graha/sign pair.
    """
    return sign in OWN_SIGNS.get(planet, ())


# ---------------------------------------------------------------------------
# Naisargika (natural) friendship table — BPHS Ch. 4.
# Used by the rule engine (feature 004) to score karaka / lagna lord
# affinities. The table is symmetric by spec; conflicts in the source
# resolve toward the more cautious reading (enemy beats neutral beats
# friend) so callers get a single canonical verdict per ordered pair.
# ---------------------------------------------------------------------------

# Per-planet friend / enemy lists. Anything not in either list is "sama"
# (neutral). The table mirrors the dignity comments in
# ``PlanetDictionary.planet_strength`` (Sun/Moon/Mars/Jupiter form one
# friend cluster; Mercury/Venus/Saturn form another).
_NAISARGIKA_FRIENDS: dict[str, set[str]] = {
    "Sun":     {"Moon", "Mars", "Jupiter"},
    "Moon":    {"Sun", "Mercury"},
    "Mars":    {"Sun", "Moon", "Jupiter"},
    "Mercury": {"Sun", "Venus"},
    "Jupiter": {"Sun", "Moon", "Mars"},
    "Venus":   {"Mercury", "Saturn"},
    "Saturn":  {"Mercury", "Venus"},
    # Rahu/Ketu follow Saturn/Mars per BPHS Ch. 4.
    "Rahu":    {"Mercury", "Venus", "Saturn"},
    "Ketu":    {"Sun", "Mars", "Jupiter"},
}

_NAISARGIKA_ENEMIES: dict[str, set[str]] = {
    "Sun":     {"Venus", "Saturn"},
    "Moon":    set(),
    "Mars":    {"Mercury"},
    "Mercury": {"Moon"},
    "Jupiter": {"Mercury", "Venus"},
    "Venus":   {"Sun", "Moon"},
    "Saturn":  {"Sun", "Moon", "Mars"},
    "Rahu":    {"Sun", "Moon", "Mars"},
    "Ketu":    {"Mercury", "Venus", "Saturn"},
}


def get_friendship(planet_a: str, planet_b: str) -> str:
    """Return naisargika friendship between two planets (symmetric).

    Args:
        planet_a / planet_b: Planet names matching the keys in
            ``PlanetDictionary.planet_strength`` ("Sun", "Moon", "Mars",
            "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu").

    Returns:
        ``"mitra"`` (friend), ``"shatru"`` (enemy), or ``"sama"`` (neutral).

    Notes:
        Symmetry is enforced: if either direction names the other an
        enemy, the result is ``"shatru"``. If neither names the other an
        enemy and at least one names the other a friend, the result is
        ``"mitra"``. Otherwise ``"sama"``.

        ``planet_a == planet_b`` is treated as ``"sama"`` (a planet is
        not its own friend or enemy in the naisargika system).
    """
    if planet_a == planet_b:
        return "sama"

    a_friends = _NAISARGIKA_FRIENDS.get(planet_a, set())
    a_enemies = _NAISARGIKA_ENEMIES.get(planet_a, set())
    b_friends = _NAISARGIKA_FRIENDS.get(planet_b, set())
    b_enemies = _NAISARGIKA_ENEMIES.get(planet_b, set())

    if planet_b in a_enemies or planet_a in b_enemies:
        return "shatru"
    if planet_b in a_friends or planet_a in b_friends:
        return "mitra"
    return "sama"
