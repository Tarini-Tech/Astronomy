"""Counting forwards around the rashi and nakshatra cycles.

The rest of the library counts BACKWARDS — given two signs it returns the
position of one from the other (``interpretation.chandrabala.calculate_chandra_bala``),
and given two stars it returns the tara (``interpretation.bala.tara_bala``). This module goes
the other way: given a starting sign or star and a position, it names the one
that stands there.

That is what a rule phrased as a position rather than a name needs. MC 13.1
asks for the entry lagna to fall in an upachaya house — the 3rd, 6th, 10th or
11th — counted from the owner's janma rashi and natal ascendant. The verse
names positions, and only the native's birth data turns them into signs: for a
Vrishchika native they resolve to Makara, Mesha, Simha and Kanya; for a Mesha
native, to Mithuna, Kanya, Makara and Kumbha. (The verse's other clause, the
sthira ascendants, is ABSOLUTE — the four fixed rashis, not houses counted from
anything — and needs no counting at all.) Nothing here knows about any rule: it
does the counting, and the caller decides which positions to ask for.

CONVENTION — positions are 1-based and INCLUSIVE of the starting point, which
is how the classical texts count and how the two functions above already count.
The 1st from Vrishchika is Vrishchika itself; the 3rd is Makara. Positions wrap
(the 13th from a sign is that sign again) and may be given as zero or negative
to count backwards: the 0th from Vrishchika is Tula, as is the -12th.
"""

RASHIS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

# Sanskrit names, in the same order, so a caller holding either vocabulary can
# count. The graph uses these; muhurat_core uses the English above.
RASHIS_SANSKRIT = [
    "Mesha", "Vrishabha", "Mithuna", "Karka", "Simha", "Kanya",
    "Tula", "Vrishchika", "Dhanu", "Makara", "Kumbha", "Meena",
]

_RASHI_ALIASES = {"Mina": "Meena", "Vrischika": "Vrishchika", "Dhanus": "Dhanu"}

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada",
    "Revati",
]

# Spellings that appear in the graph and in older data files.
_NAKSHATRA_ALIASES = {
    "Dhanishtha": "Dhanishta", "Mrigashirsha": "Mrigashira", "Moola": "Mula",
    "Jyestha": "Jyeshtha", "Shatabhishak": "Shatabhisha", "Ashvini": "Ashwini",
}


def _index(cycle, aliases, name, kind):
    """Resolve a name to its 0-based index in one of the two cycles."""
    if not isinstance(name, str):
        raise TypeError(f"{kind} must be a name, got {type(name).__name__}")
    key = " ".join(name.split()).title()
    key = aliases.get(key, key)
    try:
        return cycle.index(key)
    except ValueError:
        raise ValueError(f"Unknown {kind}: {name!r}") from None


def _nth(cycle, aliases, start, n, kind):
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError(f"position must be an int, got {type(n).__name__}")
    return cycle[(_index(cycle, aliases, start, kind) + n - 1) % len(cycle)]


def nth_sign_from(sign, n):
    """The rashi standing n places from `sign`, counting inclusively.

    Accepts and returns English names (``nth_sign_from("Scorpio", 3)`` ->
    ``"Capricorn"``). Use `nth_rashi_from` for Sanskrit names.
    """
    return _nth(RASHIS, {}, sign, n, "rashi")


def nth_rashi_from(rashi, n):
    """As `nth_sign_from`, in Sanskrit names — the vocabulary the graph uses.

    ``nth_rashi_from("Vrishchika", 3)`` -> ``"Makara"``.
    """
    return _nth(RASHIS_SANSKRIT, _RASHI_ALIASES, rashi, n, "rashi")


def nth_nakshatra_from(nakshatra, n):
    """The nakshatra standing n places from `nakshatra`, counting inclusively.

    ``nth_nakshatra_from("Anuradha", 3)`` -> ``"Mula"``. The tara of the result
    is ``((n - 1) % 9) + 1`` and its turn ``((n - 1) // 9) + 1``, which is the
    inverse of ``interpretation.bala.tara_bala``.
    """
    return _nth(NAKSHATRAS, _NAKSHATRA_ALIASES, nakshatra, n, "nakshatra")


def signs_at(sign, positions):
    """The rashis standing at each of `positions` from `sign`, deduplicated and
    returned in the cycle's own order rather than the order asked for.

    This is the shape a rule wants: give it the upachaya positions and it names
    the signs. ``signs_at("Scorpio", [3, 6, 10, 11])`` ->
    ``["Aries", "Leo", "Virgo", "Capricorn"]``.
    """
    found = {nth_sign_from(sign, n) for n in positions}
    return [s for s in RASHIS if s in found]


def rashis_at(rashi, positions):
    """As `signs_at`, in Sanskrit names."""
    found = {nth_rashi_from(rashi, n) for n in positions}
    return [s for s in RASHIS_SANSKRIT if s in found]


def position_of_sign(start, sign):
    """The inverse: which position `sign` occupies counted from `start`.

    ``position_of_sign("Scorpio", "Virgo")`` -> ``11``. Always 1..12.
    """
    a = _index(RASHIS, {}, start, "rashi")
    b = _index(RASHIS, {}, sign, "rashi")
    return ((b - a) % 12) + 1


def position_of_nakshatra(start, nakshatra):
    """The inverse for stars: ``position_of_nakshatra("Anuradha", "Mula")`` ->
    ``3``. Always 1..27. This is the count `interpretation.bala.tara_bala` reduces to a
    tara and a turn.
    """
    a = _index(NAKSHATRAS, _NAKSHATRA_ALIASES, start, "nakshatra")
    b = _index(NAKSHATRAS, _NAKSHATRA_ALIASES, nakshatra, "nakshatra")
    return ((b - a) % 27) + 1
