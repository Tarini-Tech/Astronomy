"""Vedic divisional chart (varga) sign-mapping rules.

Given a planet's natal sign and degree-within-sign, `divisional_sign(...)` returns
the sign the planet occupies in the requested Dn divisional chart.

Sign indices throughout this module are 0-based (Aries=0, ..., Pisces=11).
"""

SUPPORTED_VARGAS = [1, 2, 3, 4, 7, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60]

# Sign quality (Movable / Fixed / Dual)
MOVABLE_SIGNS = {0, 3, 6, 9}    # Aries, Cancer, Libra, Capricorn
FIXED_SIGNS   = {1, 4, 7, 10}   # Taurus, Leo, Scorpio, Aquarius
DUAL_SIGNS    = {2, 5, 8, 11}   # Gemini, Virgo, Sagittarius, Pisces

# Element grouping (used by Parashari D27)
FIERY_SIGNS  = {0, 4, 8}    # Aries, Leo, Sagittarius
EARTHY_SIGNS = {1, 5, 9}    # Taurus, Virgo, Capricorn
AIRY_SIGNS   = {2, 6, 10}   # Gemini, Libra, Aquarius
WATERY_SIGNS = {3, 7, 11}   # Cancer, Scorpio, Pisces


def is_odd_sign(sign_idx):
    """True for the 1st/3rd/5th... signs (Aries=0 → True, Taurus=1 → False, ...)."""
    return sign_idx % 2 == 0


def _equal_amsha(natal_sign_idx, degree_within_sign, varga_n, start_sign_idx):
    """Helper for vargas with equal amsha sizes: position into the (start, start+1, ...) zodiacal chain."""
    amsha_size = 30.0 / varga_n
    amsha_idx = min(int(degree_within_sign // amsha_size), varga_n - 1)
    return (start_sign_idx + amsha_idx) % 12


def divisional_sign(natal_sign_idx, degree_within_sign, varga_n):
    """Return the divisional sign index (0..11) for a planet's natal sign and degree.

    Args:
        natal_sign_idx (int): 0..11 (Aries..Pisces).
        degree_within_sign (float): 0..30, the planet's degree within its natal sign.
        varga_n (int): the divisional chart number; must be in SUPPORTED_VARGAS.

    Returns:
        int: divisional sign index, 0..11.

    Raises:
        ValueError: if varga_n is not supported.
    """
    if varga_n not in SUPPORTED_VARGAS:
        raise ValueError(
            f"Unsupported varga: D{varga_n}. Supported: {SUPPORTED_VARGAS}"
        )

    if varga_n == 1:
        return natal_sign_idx

    if varga_n == 2:
        # Hora: odd signs first half → Leo, second half → Cancer; even reversed.
        first_half = degree_within_sign < 15
        if is_odd_sign(natal_sign_idx):
            return 4 if first_half else 3
        return 3 if first_half else 4

    if varga_n == 3:
        # Drekkana: 10° each, offsets 0/4/8 from natal sign.
        amsha_idx = min(int(degree_within_sign // 10), 2)
        return (natal_sign_idx + [0, 4, 8][amsha_idx]) % 12

    if varga_n == 4:
        # Chaturthamsha: 7°30′, offsets 0/3/6/9.
        amsha_idx = min(int(degree_within_sign // 7.5), 3)
        return (natal_sign_idx + [0, 3, 6, 9][amsha_idx]) % 12

    if varga_n == 7:
        start = natal_sign_idx if is_odd_sign(natal_sign_idx) else (natal_sign_idx + 6) % 12
        return _equal_amsha(natal_sign_idx, degree_within_sign, 7, start)

    if varga_n == 9:
        if natal_sign_idx in MOVABLE_SIGNS:
            start = natal_sign_idx
        elif natal_sign_idx in FIXED_SIGNS:
            start = (natal_sign_idx + 8) % 12
        else:
            start = (natal_sign_idx + 4) % 12
        return _equal_amsha(natal_sign_idx, degree_within_sign, 9, start)

    if varga_n == 10:
        start = natal_sign_idx if is_odd_sign(natal_sign_idx) else (natal_sign_idx + 8) % 12
        return _equal_amsha(natal_sign_idx, degree_within_sign, 10, start)

    if varga_n == 12:
        return _equal_amsha(natal_sign_idx, degree_within_sign, 12, natal_sign_idx)

    if varga_n == 16:
        if natal_sign_idx in MOVABLE_SIGNS:
            start = 0
        elif natal_sign_idx in FIXED_SIGNS:
            start = 4
        else:
            start = 8
        return _equal_amsha(natal_sign_idx, degree_within_sign, 16, start)

    if varga_n == 20:
        if natal_sign_idx in MOVABLE_SIGNS:
            start = 0
        elif natal_sign_idx in FIXED_SIGNS:
            start = 8
        else:
            start = 4
        return _equal_amsha(natal_sign_idx, degree_within_sign, 20, start)

    if varga_n == 24:
        start = 4 if is_odd_sign(natal_sign_idx) else 3
        return _equal_amsha(natal_sign_idx, degree_within_sign, 24, start)

    if varga_n == 27:
        # Parashari Saptavimshamsha: by element group.
        if natal_sign_idx in FIERY_SIGNS:
            start = 0
        elif natal_sign_idx in EARTHY_SIGNS:
            start = 3
        elif natal_sign_idx in AIRY_SIGNS:
            start = 6
        else:
            start = 9
        return _equal_amsha(natal_sign_idx, degree_within_sign, 27, start)

    if varga_n == 30:
        # Trimshamsha: unequal divisions, planet → its ruled sign (Parashari).
        d = degree_within_sign
        if is_odd_sign(natal_sign_idx):
            # Mars 0–5°, Saturn 5–10°, Jupiter 10–18°, Mercury 18–25°, Venus 25–30°
            if d < 5:
                return 0   # Aries (Mars)
            if d < 10:
                return 10  # Aquarius (Saturn)
            if d < 18:
                return 8   # Sagittarius (Jupiter)
            if d < 25:
                return 2   # Gemini (Mercury)
            return 6       # Libra (Venus)
        else:
            # Even: Venus 0–5°, Mercury 5–12°, Jupiter 12–20°, Saturn 20–25°, Mars 25–30°
            if d < 5:
                return 1   # Taurus (Venus)
            if d < 12:
                return 5   # Virgo (Mercury)
            if d < 20:
                return 11  # Pisces (Jupiter)
            if d < 25:
                return 9   # Capricorn (Saturn)
            return 7       # Scorpio (Mars)

    if varga_n == 40:
        start = 0 if is_odd_sign(natal_sign_idx) else 6
        return _equal_amsha(natal_sign_idx, degree_within_sign, 40, start)

    if varga_n == 45:
        if natal_sign_idx in MOVABLE_SIGNS:
            start = 0
        elif natal_sign_idx in FIXED_SIGNS:
            start = 4
        else:
            start = 8
        return _equal_amsha(natal_sign_idx, degree_within_sign, 45, start)

    if varga_n == 60:
        return _equal_amsha(natal_sign_idx, degree_within_sign, 60, natal_sign_idx)

    # Unreachable due to the SUPPORTED_VARGAS guard above.
    raise ValueError(f"Unsupported varga: D{varga_n}")
