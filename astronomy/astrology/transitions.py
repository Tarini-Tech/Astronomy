"""
Calculation models for muhurat transitions
This module calculates the following transitions:
    Ascendant: calculate_ascendant_transitions
    Sunrise: calculate_sunrise_transitions
    Chaughadi: calculate_chaughadi_transitions
    Panchang: calculate_panchang_transitions
    Graha positions: graha_longitudes_at, graha_boundary_crossings, graha_nakshatra_changes
"""
# pylint: disable=c-extension-no-member

import bisect
from muhurat_core.generic.location import julian_to_local, julday, revjul
from .ephemeris import get_sunrise, calculate_lagna, get_planet_position, get_sunset
from .tithi import Tithi
from muhurat_core.generic.place import Place
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")


def calculate_ascendant_transitions(place,start_date,end_date=None):
    """
    Ultra-optimized calculation of exact ascendant sign transitions between sunrises.
    Uses astronomical knowledge of ascendant movement patterns for maximum efficiency.
    """
    if isinstance(place, Place):
        latitude,longitude = place.ret_lat_long()
    else:
        logger.error("Transitions: calculate_ascendant_transitions: Invalid place")
        return []

    def get_sign(planet_longitude):
        # Calculate Zodiac Sign
        zodiac_signs = [
            "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
            "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
        ]

        sign_index = int(planet_longitude // 30)  # Divide by 30° to get sign index
        degree_in_sign = planet_longitude % 30  # Degree within the sign
        return sign_index,zodiac_signs[sign_index], degree_in_sign

    # Astronomical constants
    if latitude < 23:
        max_sign_duration = 2.5  # 12 hours maximum in a sign
    elif latitude < 66:
        max_sign_duration = 4.5  # 4.5 hours maximum in a sign
    else:
        max_sign_duration = 15   # 4.5 hours maximum in a sign

    # Adaptive search algorithm
    sign_changes = []
    # current_jd = sunrise_jd
    current_jd = start_date

    while current_jd < end_date:

        # Calculate expected next check time based on current ascendant speed
        asc_now = calculate_lagna(current_jd, longitude, latitude)
        asc_plus_1h = calculate_lagna(current_jd + 1/24, longitude, latitude)
        speed = (asc_plus_1h - asc_now) % 360  # degrees per hour
        asc_now_sign, asc_now_sign_name ,asc_now_degree_in_sign = get_sign(asc_now)

        if speed < 0.1:  # Very slow movement - check less frequently
            next_check = min(current_jd + max_sign_duration / 24, end_date)
        else:
            # Time needed to traverse 30 degrees at current speed
            time_to_next_sign = (30 - asc_now_degree_in_sign) / speed
            next_check = min(
                current_jd + time_to_next_sign * 1.2 / 24,
                current_jd + max_sign_duration,
                end_date
            )

        # Check if sign changed
        next_asc = calculate_lagna(next_check, longitude, latitude)
        next_asc_sign,next_asc_sign_name,next_asc_degree_in_sign = get_sign(next_asc)

        if next_asc_sign != asc_now_sign:
            # Binary search to find exact transition moment
            low = current_jd
            high = next_check
            for _ in range(8):  # 8 iterations gives precision of ~1 minute
                mid = (low + high) / 2
                mid_asc = calculate_lagna(mid, longitude, latitude)
                mid_sign,mid_sign_name,mid_degree_in_sign = get_sign(mid_asc)
                if mid_sign == asc_now_sign:
                    low = mid
                else:
                    high = mid

            tran_asc = calculate_lagna(high, longitude, latitude)
            tran_sign, tran_sign_name, tran_degree_in_sign = get_sign(tran_asc)

            sign_changes.append([
                high,
                tran_sign_name,
                tran_degree_in_sign
            ])

        current_jd = next_check

    if not sign_changes:
        sign_changes.append([
            start_date,
            asc_now_sign_name,
            asc_now_degree_in_sign
        ])

    return sign_changes

def calculate_sunrise_transitions(place,start_date,end_date):
    # Calculate the sunrise times in the period (start_date,end_date)

    sunrise = []
    if isinstance(place, Place):
        # jDate = place.ret_julianDay()
        latitude,longitude = place.ret_lat_long()
    else:
        logger.error("Transitions: calculate_sunrise_transitions - Invalid Place")
        return None


    year, month, day, hour = revjul(start_date)
    # Define Julian date at midnight
    jd = julday(year, month, day, 0)

    sunrise_jd = get_sunrise(jd, latitude,longitude)
    if sunrise_jd < start_date:
        jd = jd + 1
        sunrise_jd = get_sunrise(jd,latitude,longitude)

    while sunrise_jd < (end_date+1):
        sunrise.append([sunrise_jd + (1/1440)])
        jd = jd +1
        sunrise_jd = get_sunrise(jd, latitude, longitude)

    return sunrise


def calculate_chaughadi_transitions(place,sunrise):
    # calculate chaughadi transition times


    if isinstance(place, Place):
    # jDate = place.ret_julianDay()
        latitude,longitude = place.ret_lat_long()
    else:
        logger.error("Transitions: calculate_chaughadi_transitions - Invalid Placce")
        return None

    all_chaughadis = []

    try:
        for i in range(len(sunrise)-1):
            sunrise_jd = sunrise[i]
            sunset_jd = get_sunset(sunrise_jd,latitude,longitude)
            next_sunrise_jd = sunrise[i + 1] if i + 1 < len(
                sunrise) else sunrise_jd + 1  # assume +1 day if missing

            # Daytime
            day_duration = sunset_jd - sunrise_jd
            day_chaughadi_duration = day_duration / 8

            # Nighttime
            night_duration = next_sunrise_jd - sunset_jd
            night_chaughadi_duration = night_duration / 8

            # Calculate day chaughadis
            day_chaughadis = [sunrise_jd + j * day_chaughadi_duration for j in range(8)]

            # Calculate night chaughadis
            night_chaughadis = [sunset_jd + j * night_chaughadi_duration for j in range(8)]

            all_chaughadis.append((day_chaughadis, night_chaughadis))

        return all_chaughadis

    except Exception as e:

        logger.error(f"Error in Chaughadi calculations: {str(e)}")
        return None


# One nakshatra (and one yoga) spans exactly 360/27 degrees. The old literal
# 13.3333 put the 27th boundary at 359.9991 deg, a sliver of a 28th index.
_NAK_SPAN = 360 / 27


def _panchang_indices(jd, latitude, longitude):
    """Ordinal of each panchang element at ``jd``, counted from 0 and wrapped
    into its own cycle: karana = half-tithi 0..59, tithi 0..29, yoga 0..26,
    nakshatra 0..26. Every angle is reduced mod 360 BEFORE it is divided, so
    the Moon or Sun crossing 0 deg is an ordinary change, not a drop."""
    moon = get_planet_position(jd, latitude, longitude, "Moon")
    sun = get_planet_position(jd, latitude, longitude, "Sun")
    elong = (moon - sun) % 360
    return {"karana": int(elong // 6),
            "tithi": int(elong // 12),
            "yoga": int(((moon + sun) % 360) // _NAK_SPAN),
            "nak": int((moon % 360) // _NAK_SPAN)}


def moon_sun_elongation(jd, latitude, longitude):
    """(Moon - Sun) mod 360: the angle the tithi is read from (12 deg each)."""
    return (get_planet_position(jd, latitude, longitude, "Moon")
            - get_planet_position(jd, latitude, longitude, "Sun")) % 360


def moon_longitude(jd, latitude, longitude):
    """Sidereal Moon mod 360: the angle the nakshatra is read from."""
    return get_planet_position(jd, latitude, longitude, "Moon") % 360


def next_angle_crossing(angle, degree, jd_from, latitude, longitude):
    """First instant after ``jd_from`` at which ``angle(jd, lat, lon)`` -- an
    angle that only ever increases, like ``moon_sun_elongation`` or
    ``moon_longitude`` -- reaches ``degree``.

    Steps a day at a time (the Moon gains at most ~15.4 deg a day, so a step
    never laps the circle) until the angle passes ``degree``, then bisects that
    day 30 times, well under a second. Unlike find_tithi_transition it needs
    no estimate of where the crossing is, so it never returns None."""
    offset = (angle(jd_from, latitude, longitude) - degree) % 360
    lo = jd_from
    for _ in range(40):
        hi = lo + 1.0
        nxt = (angle(hi, latitude, longitude) - degree) % 360
        if nxt < offset:                 # wrapped past `degree` inside [lo, hi]
            for _ in range(30):
                mid = (lo + hi) / 2
                if (angle(mid, latitude, longitude) - degree) % 360 < offset:
                    hi = mid
                else:
                    lo = mid
            return hi
        lo, offset = hi, nxt
    raise RuntimeError(f"angle never reached {degree} deg within 40 days")


def calculate_panchang_transitions(place,start_date,end_date):
    """The instants tithi, karana, yoga and nakshatra change in
    [start_date, end_date] (julian days), each list opening with start_date.

    Steps through the range eight hours at a time; within a step each element
    changes at most once (the shortest karana is ~10 h, yoga ~19 h, nakshatra
    ~21 h even at the Moon's fastest), and a change is bisected ten times,
    to about 28 seconds.

    A change is any DIFFERENCE in the element's ordinal. Until 2026-09-23 it
    was an INCREASE (``end // k - beg // k > 0``), which is negative across the
    360 -> 0 wrap, so every month the engine silently lost the Amavasya ->
    Shukla Pratipada and Naga -> Kimstughna change (the new moon was then
    reported as "Krishna Pratipada"), Revati -> Ashwini, and one yoga change
    (the yoga sum was not reduced mod 360 at all). See docs/roadmap.md and
    Tests/test_report_regression.py::TestKnownEngineDefects.
    """
    if isinstance(place, Place):
        latitude,longitude = place.ret_lat_long()
    else:
        logger.error("Transitions: calculate_panchang_transitions - invalid Place")
        return [],[],[],[]


    max_duration = 8  # hours per step

    tithi_changes = [[start_date]]
    changes = {"karana": [[start_date]], "yoga": [[start_date]], "nak": [[start_date]]}

    beg_time = start_date
    idx_beg = _panchang_indices(beg_time, latitude, longitude)
    while beg_time < end_date:
        end_time = beg_time + max_duration / 24
        idx_end = _panchang_indices(end_time, latitude, longitude)
        for kind in ("karana", "yoga", "nak"):
            if idx_end[kind] == idx_beg[kind]:
                continue
            low, high = beg_time, end_time
            idx_high = idx_end
            for _ in range(10):
                mid = (low + high) / 2
                idx_mid = _panchang_indices(mid, latitude, longitude)
                if idx_mid[kind] != idx_beg[kind]:
                    high, idx_high = mid, idx_mid
                else:
                    low = mid
            changes[kind].append([high])
            # Every tithi change is a karana change; record it as a tithi
            # change only when the tithi ordinal moved too.
            if kind == "karana" and idx_high["tithi"] != idx_beg["tithi"]:
                tithi_changes.append([high])
        beg_time, idx_beg = end_time, idx_end

    return tithi_changes, changes["karana"], changes["yoga"], changes["nak"]


def find_tithi_transition(place, current_jd, tithi_name, paksha, degree=None, direction="next"):
    """
    Find the exact julian date when a specific tithi transition occurs using binary search.
    
    Args:
        place: Place object containing latitude and longitude
        current_jd: Current julian date to search from
        tithi_name: Name of the tithi to find (e.g., "Pratipada", "Dwitiya", etc.)
        paksha: Paksha ("Shukla" or "Krishna")
        degree: Optional degree offset for the tithi (if None, uses table lookup)
        direction: Search direction ("next" or "previous")
        
    Returns:
        float: Julian date when the tithi transition occurs, or None if not found
    """
    if not isinstance(place, Place):
        logger.error("Transitions: find_tithi_transition - Invalid Place")
        return None
    
    latitude, longitude = place.ret_lat_long()
    
    
    # Complete tithi degree mapping table for all 30 tithis
    # Based on the Tithi class naming conventions and actual astronomical positions
    tithi_degree_map = {
        # Shukla Paksha (1-15) - Moon ahead of Sun
        "Shukla_Pratipada": 0,      # 0° (start of Shukla paksha)
        "Shukla_Dwitiya": 12,       # 12°
        "Shukla_Tritiya": 24,       # 24°
        "Shukla_Chaturthi": 36,     # 36°
        "Shukla_Panchami": 48,      # 48°
        "Shukla_Shashthi": 60,      # 60°
        "Shukla_Saptami": 72,       # 72°
        "Shukla_Ashtami": 84,       # 84°
        "Shukla_Navami": 96,        # 96°
        "Shukla_Dashami": 108,      # 108°
        "Shukla_Ekadashi": 120,     # 120°
        "Shukla_Dwadashi": 132,     # 132°
        "Shukla_Trayodashi": 144,   # 144°
        "Shukla_Chaturdashi": 156,  # 156°
        "Purnima": 168,             # 168° (near opposition)
        
        # Krishna Paksha (16-30) - Moon ahead of Sun
        "Krishna_Pratipada": 180,   # 180° (start of Krishna paksha)
        "Krishna_Dwitiya": 192,     # 192°
        "Krishna_Tritiya": 204,     # 204°
        "Krishna_Chaturthi": 216,   # 216°
        "Krishna_Panchami": 228,    # 228°
        "Krishna_Shashthi": 240,    # 240°
        "Krishna_Saptami": 252,     # 252°
        "Krishna_Ashtami": 264,     # 264°
        "Krishna_Navami": 276,      # 276°
        "Krishna_Dashami": 288,     # 288°
        "Krishna_Ekadashi": 300,    # 300°
        "Krishna_Dwadashi": 312,    # 312°
        "Krishna_Trayodashi": 324,  # 324°
        "Krishna_Chaturdashi": 336, # 336°
        "Amavasya": 348             # 348° (near conjunction)
    }
    
    # Create lookup key for the table
    # Handle special cases for Purnima and Amavasya
    if tithi_name == "Purnima":
        lookup_key = "Purnima"
    elif tithi_name == "Amavasya":
        lookup_key = "Amavasya"
    else:
        lookup_key = f"{paksha}_{tithi_name}"
    
    # Get target degree from table or use provided degree
    if degree is None:
        target_degree = tithi_degree_map.get(lookup_key)
        if target_degree is None:
            logger.error(f"Transitions: find_tithi_transition - Unknown tithi: {lookup_key}")
            return None
    else:
        target_degree = degree
    
    # Get current sun and moon positions to determine search bounds
    current_sun_pos = get_planet_position(current_jd, latitude, longitude, "Sun")
    current_moon_pos = get_planet_position(current_jd, latitude, longitude, "Moon")
    current_diff = (current_moon_pos - current_sun_pos) % 360
    
    # Calculate approximate days to target tithi based on direction
    # Moon travels ~12 degrees per day
    if direction == "next":
        # For next, find the shortest path forward to target degree
        degree_diff = (target_degree - current_diff) % 360
        if degree_diff == 0:
            degree_diff = 360  # If we're exactly at target, go to next occurrence
        estimated_days = degree_diff / 12.0
        estimated_jd = current_jd + estimated_days
        lower_bound = estimated_jd - 2.5  # 2.5 days before estimated
        upper_bound = estimated_jd + 2.5  # 2.5 days after estimated
    else:  # previous
        # For previous, find the shortest path backward to target degree
        degree_diff = (current_diff - target_degree) % 360
        if degree_diff == 0:
            degree_diff = 360  # If we're exactly at target, go to previous occurrence
        estimated_days = degree_diff / 12.0
        estimated_jd = current_jd - estimated_days
        lower_bound = estimated_jd - 2.5  # 2.5 days before estimated
        upper_bound = estimated_jd + 2.5  # 2.5 days after estimated
    
    # Binary search to find exact tithi transition
    precision = 1.0 / (24 * 60 * 60)  # ~1 second precision
    max_iterations = 12
    
    for iteration in range(max_iterations):
        if upper_bound - lower_bound < precision:
            break
            
        mid_jd = (lower_bound + upper_bound) / 2
        
        # Get sun and moon positions at midpoint
        sun_pos = get_planet_position(mid_jd, latitude, longitude, "Sun")
        moon_pos = get_planet_position(mid_jd, latitude, longitude, "Moon")
        diff = (moon_pos - sun_pos) % 360
        
        # Check if we're close to target degree (within 0.008 degrees)
        if abs(diff - target_degree) < 0.008:
            return mid_jd
        
        # Binary search logic based on moon-sun difference and target degree
        # Handle circular nature of degrees (359° → 0°)
        # Check if we've crossed the 180° mark
        if abs(diff - target_degree) > 180:
            # We've crossed the 180° mark, flip the direction
            if diff < target_degree:
                upper_bound = mid_jd  # Move backward instead of forward
            else:
                lower_bound = mid_jd  # Move forward instead of backward
        else:
            # Normal case: no circular boundary crossing
            if diff < target_degree:
                lower_bound = mid_jd
            else:
                upper_bound = mid_jd
    
    # If we reach here, we found the approximate transition
    final_jd = (lower_bound + upper_bound) / 2
    final_sun_pos = get_planet_position(final_jd, latitude, longitude, "Sun")
    final_moon_pos = get_planet_position(final_jd, latitude, longitude, "Moon")
    final_diff = (final_moon_pos - final_sun_pos) % 360

    # Circular distance, not a plain linear diff: target_degree=0 (Shukla
    # Pratipada, the tithi right after Amavasya=348) is the wraparound
    # point of the whole 0-360 table, so the binary search can converge to
    # e.g. final_diff=359.9995 -- genuinely 0.0005 degrees from the target
    # going the other way around the circle, but abs(359.9995 - 0) =
    # 359.9995, which fails a plain linear check and made this search
    # return None for a transition it had actually found. Found via the
    # drikpanchang.com comparison loop: MonthCalculator (which searches for
    # exactly this transition to place the amanta/purnimanta month
    # boundary) returned amanta_month/purnimanta_month = "Unknown" for
    # 2026-06-15 as a result. The binary search loop above already
    # correctly handles this wraparound (its `if abs(diff - target_degree)
    # > 180` branch); only this final verification check didn't.
    circular_diff = min(abs(final_diff - target_degree), 360 - abs(final_diff - target_degree))
    # 0.02 deg, not 0.01: get_planet_position may serve a position computed up
    # to +-1 minute away (position_cache.py). Bound: 12 halvings of the 5-day
    # window leave final_jd within 0.88 min of the crossing, and the Moon gains
    # on the Sun at most ~0.0100 deg/min, so <= 0.0088 deg from the search; the
    # cached positions this check reads add <= 0.0100 deg; 0.0188 in all. At
    # 0.01 about a fifth of get_month_names calls returned None under the cache
    # and build_slots.py crashed; measured misses reach 0.0151 (New Delhi,
    # 2026-10-01), so 0.015 was not enough either. Cache off, the worst is 0.0087.
    if circular_diff < 0.02:
        return final_jd
    else:
        logger.warning(f"Could not find exact {tithi_name} ({paksha}) transition within search bounds, closest diff: {circular_diff:.4f}°")
        return None


# ---------------------------------------------------------------------------
# Placeholders — to be hand-implemented against classical Vedic texts.
# See TODOs.md (repo root). Calling these raises NotImplementedError.
# Signatures, docstrings, and return shapes are FROZEN — call sites in the
# muhurat orchestrator depend on them; do not rename or change parameter
# order without coordinating.
# ---------------------------------------------------------------------------


def get_sankranti(start_jd, end_jd, place):
    """Return sun-ingress (sankranti) moments into each rashi within a window.

    Used by the muhurat orchestrator's date-candidate exclusion stage:
    sankranti days are classically inauspicious for most muhurats.

    Args:
        start_jd (float): start Julian day (UT).
        end_jd   (float): end Julian day (UT), exclusive.
        place    (Place): location object (used for tz when reporting local times).

    Returns:
        list[dict]: each entry has the shape
            {
                "jd_utc": float,            # ingress instant in UT julian days
                "local_dt": datetime,       # tz-aware local datetime
                "from_rashi": str,          # outgoing sign name
                "to_rashi": str,            # incoming sign name
                "type": str,                # e.g. "Makara Sankranti", "Mesha Sankranti"
            }

    The instants come from muhurat_core.astrology.sankranti (a binary search
    on month.sun_sign, the adhik-maas sign test); they are geocentric, and
    ``place`` only sets the time zone of ``local_dt``.
    """
    # Imported here: sankranti imports month, which imports this module.
    from .sankranti import sankrantis_between

    timezone = place.ret_timezone() or "UTC"
    return [{"jd_utc": s["jd_utc"],
             "local_dt": julian_to_local(s["jd_utc"], timezone),
             "from_rashi": s["from_rashi"],
             "to_rashi": s["rashi"],
             "type": s["name"]}
            for s in sankrantis_between(start_jd, end_jd)]


def get_navamsha_transitions(start_jd, end_jd, place):
    """Return navamsha (D9) lagna change moments within a window.

    Used by the muhurat orchestrator's lagna/navamsha evaluation stage to
    locate stable navamsha sub-windows (~12-15 minutes each) inside a
    candidate time slot.

    Args:
        start_jd (float): start Julian day (UT).
        end_jd   (float): end Julian day (UT), exclusive.
        place    (Place): location object (lat/lon required for ascendant).

    Returns:
        list[dict]: each entry has the shape
            {
                "jd_utc": float,                 # transition instant
                "local_dt": datetime,            # tz-aware local datetime
                "navamsha_sign": str,            # incoming D9 sign name
                "navamsha_lord": str,            # planet ruling that D9 sign
                "rasi_lagna_sign": str,          # current D1 sign for context
                "rasi_lagna_degree": float,      # degrees within D1 sign
            }

    Notes for hand-implementation:
        Mirror calculate_ascendant_transitions(...) but step by D9 amsha
        boundaries (3°20' of zodiac per amsha). Use varga.divisional_sign(
        natal_sign, deg, 9) on the moving lagna degree.
    """
    # TODO(user): implement against classical Vedic D9 navamsha rules
    # (Brihat Parashara Hora Shastra navamsha computation).
    raise NotImplementedError(
        "get_navamsha_transitions is a placeholder — see TODOs.md. "
        "Hand-implement against classical D9 amsha rules."
    )



# ---------------------------------------------------------------------------
# Daan occasion detection.
#
# An occasion is a named tithi (Amavasya or Purnima today) observed on the
# calendar day whose sunrise falls within that tithi's span — suryodaya-vyapini,
# the same "tithi prevailing just after sunrise" rule the interactive panchang
# uses. Sunrise varies by ~an hour across India, so two temples on either side
# of a tithi boundary legitimately observe the same tithi on different civil
# days; that is why detection is per (place) and the Supabase side groups the
# results.
#
# Sankranti is deliberately NOT here: get_sankranti() above gives the ingress
# instant, but there is no punya-kala rule to turn it into an observance day.
# Callers gate on the admin API's SUPPORTED_OCCASION_KINDS.
# ---------------------------------------------------------------------------

# tithi_name -> (paksha, target moon-minus-sun degree). Only the two supported
# occasion kinds; matches the table inside find_tithi_transition.
_OCCASION_TITHI = {
    "amavasya": ("Amavasya", "Krishna", 348),
    "purnima": ("Purnima", "Shukla", 168),
}


def local_midnight_jd(civil_date, timezone):
    """Julian day of the UTC instant at which `civil_date` BEGINS in `timezone`.

    get_julian_day() takes a UTC datetime. Handing it a naive LOCAL midnight
    silently anchors the search 05:30 into the Indian day, and get_sunrise()
    scans FORWARD from its argument -- so for any place whose sunrise precedes
    that offset it returns the NEXT day's sunrise, and the observance lands a
    day late. That is not a fringe case: Varanasi rises at 05:11 and Kolkata at
    04:55 in June, both the wrong side of it. Converting properly is what makes
    `observance_date` and `sunrise_at` describe the same morning.
    """
    import datetime as _dt
    import pytz
    from muhurat_core.generic.location import get_julian_day

    zone = pytz.timezone(timezone)
    local = zone.localize(_dt.datetime.combine(civil_date, _dt.time.min))
    return get_julian_day(local.astimezone(pytz.utc).replace(tzinfo=None))


def _observance_day_for_span(place, t_start_jd, t_end_jd, timezone):
    """Return (date, sunrise_jd) for the civil day whose sunrise falls inside
    [t_start_jd, t_end_jd). Falls back to the local date of t_start on a kshaya
    tithi (one that begins and ends between two sunrises, so no sunrise is
    inside it)."""
    import datetime as _dt

    latitude, longitude = place.ret_lat_long()
    base_local_date = julian_to_local(t_start_jd, timezone).date()
    for offset in (-1, 0, 1, 2):
        d = base_local_date + _dt.timedelta(days=offset)
        midnight_jd = local_midnight_jd(d, timezone)
        sunrise_jd = get_sunrise(midnight_jd, latitude, longitude)
        if sunrise_jd is None:
            continue
        if t_start_jd <= sunrise_jd < t_end_jd:
            return d, sunrise_jd
    return base_local_date, None


def next_tithi_occurrences(place, start_date, end_date, tithi_name, paksha, timezone="Asia/Kolkata"):
    """Every occurrence of a named tithi whose OBSERVANCE day lies in
    [start_date, end_date).

    Args:
        place: Place with latitude/longitude.
        start_date, end_date: datetime.date bounds; end is exclusive.
        tithi_name: "Amavasya" or "Purnima" (case-insensitive).
        paksha: "Krishna"/"Shukla"; accepted for signature symmetry, ignored for
            these two tithis (their target degree is unambiguous).
        timezone: IANA tz of the temple, used to resolve the civil day.

    Returns:
        list[dict], each:
            {
                "observance_date": date,   # bare calendar day, temple-local
                "tithi_start_jd": float,   # UT julian day the tithi begins
                "tithi_end_jd": float,     # UT julian day it ends
                "sunrise_jd": float|None,  # sunrise used, None on a kshaya tithi
            }
    """
    # Validate the kind before importing the ephemeris, so an unsupported kind
    # is a clean ValueError even in an environment without swisseph.
    key = (tithi_name or "").strip().lower()
    if key not in _OCCASION_TITHI:
        raise ValueError(
            f"unsupported occasion tithi {tithi_name!r}; supported: "
            f"{', '.join(sorted(_OCCASION_TITHI))}"
        )

    canonical_name, canonical_paksha, target_degree = _OCCASION_TITHI[key]
    next_degree = (target_degree + 12) % 360

    # Search from a couple of days before the window so an occurrence whose
    # tithi starts before start_date but is observed inside it is not missed.
    cursor = local_midnight_jd(start_date, timezone) - 2.0
    end_limit = local_midnight_jd(end_date, timezone)

    results = []
    guard = 0
    while cursor < end_limit + 2.0 and guard < 400:
        guard += 1
        t_start = find_tithi_transition(place, cursor, canonical_name, canonical_paksha, direction="next")
        if t_start is None:
            break
        t_end = find_tithi_transition(place, t_start + 0.01, canonical_name, canonical_paksha,
                                      degree=next_degree, direction="next")
        if t_end is None:
            # Could not bound the tithi; skip past this start and continue.
            cursor = t_start + 15.0
            continue
        obs_date, sunrise_jd = _observance_day_for_span(place, t_start, t_end, timezone)
        if start_date <= obs_date < end_date:
            results.append({
                "observance_date": obs_date,
                "tithi_start_jd": t_start,
                "tithi_end_jd": t_end,
                "sunrise_jd": sunrise_jd,
            })
        # Tithis of a given name recur ~29.53 days apart; advance well past this
        # one without risking skipping the next.
        cursor = t_start + 15.0

    return results


# ---------------------------------------------------------------------------
# Graha positions: each graha's sidereal longitude, the arcs of the zodiac it
# stands in, and the instants it crosses an arc boundary.
#
# A graha's nakshatra is its sidereal (Lahiri) longitude in 27 equal parts of
# 13 deg 20 min, Ashwini first -- the division the Moon's nakshatra uses
# (nakshatra.Nakshatra). Positions are geocentric, so an instant is the same
# everywhere. Ketu is not an ephemeris body: it is always Rahu + 180 deg.
#
# graha_boundary_crossings() takes any set of boundary degrees (the caller's
# nakshatra, pada or other spans) and samples each graha often enough that
# even the fastest graha, the Moon (under MAX_DAILY_MOTION deg a day), cannot
# pass two boundaries between samples: the step is the narrowest arc over that
# motion, never more than GRAHA_NAKSHATRA_STEP. Each step whose ends fall in
# different arcs is bisected with the position cache taken out
# (sankranti.exact_positions: the cache answers within +-1 minute, which a
# one-minute bisection would keep re-reading). A retrograde graha stationing on
# a boundary and crossing it twice within one step is not seen; the arc
# reported at both ends is still right.
# ---------------------------------------------------------------------------

NAKSHATRA_SPAN = 360.0 / 27
NAKSHATRA_BOUNDARIES = tuple(i * NAKSHATRA_SPAN for i in range(27))
GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
MOON = "Moon"                          # the body whose nakshatra the panchang reads
GRAHA_NAKSHATRA_STEP = 0.25            # days between samples, at most
GRAHA_NAKSHATRA_RESOLUTION = 1.0 / 1440  # bisect to one minute
MAX_DAILY_MOTION = 16.0                # deg/day; the Moon's is under 15.4
BOUNDARY_TOLERANCE = 1e-4              # deg; boundaries closer than this are one
_OPPOSITE_OF = {"Ketu": "Rahu"}        # a point read as opposite an ephemeris body


def graha_longitude(jd, graha):
    """Sidereal longitude in [0, 360) of ``graha`` (an ephemeris name, or
    "Ketu") at the UT Julian day ``jd``."""
    body = _OPPOSITE_OF.get(graha)
    if body is not None:
        return (get_planet_position(jd, 0.0, 0.0, body) + 180.0) % 360.0
    return get_planet_position(jd, 0.0, 0.0, graha) % 360.0


def graha_longitudes_at(jd, grahas=GRAHAS):
    """{graha: sidereal longitude} at the UT Julian day ``jd``."""
    return {g: graha_longitude(jd, g) for g in grahas}


def in_span(longitude, start, end):
    """True when ``longitude`` lies in [start, end), the span read forward from
    ``start``: one whose end is at or below its start runs through 360/0
    (Revati's ends at 360, which is 0)."""
    lon, s, e = longitude % 360.0, start % 360.0, end % 360.0
    if s < e:
        return s <= lon < e
    return lon >= s or lon < e


def normalise_boundaries(boundaries):
    """``boundaries`` in [0, 360), sorted, those within BOUNDARY_TOLERANCE of
    the one before (or of 360 = 0) dropped."""
    out = []
    for b in sorted(x % 360.0 for x in boundaries):
        if not out or b - out[-1] > BOUNDARY_TOLERANCE:
            out.append(b)
    if len(out) > 1 and 360.0 - out[-1] <= BOUNDARY_TOLERANCE:
        out.pop()
    return tuple(out)


def arc_start(longitude, boundaries):
    """The boundary that opens the arc ``longitude`` stands in, ``boundaries``
    normalised; below the first boundary is the last arc, wrapping 360."""
    i = bisect.bisect_right(boundaries, longitude % 360.0) - 1
    return boundaries[i % len(boundaries)]


def graha_boundary_crossings(start_jd, end_jd, grahas, boundaries):
    """Every instant in (start_jd, end_jd) at which one of ``grahas`` crosses
    one of ``boundaries`` (degrees, any order), in time order, within a minute:
    [(jd, graha, arc start before, arc start after)]."""
    from .sankranti import exact_positions
    bounds = normalise_boundaries(boundaries)
    if not bounds or not grahas:
        return []
    gaps = [b - a for a, b in zip(bounds, bounds[1:])] + [bounds[0] + 360.0 - bounds[-1]]
    step = min(GRAHA_NAKSHATRA_STEP, 0.9 * min(gaps) / MAX_DAILY_MOTION)
    arc = lambda jd, g: arc_start(graha_longitude(jd, g), bounds)  # noqa: E731
    out = []
    with exact_positions():
        for g in grahas:
            a, ia = start_jd, arc(start_jd, g)
            while a < end_jd:
                b = min(a + step, end_jd)
                ib = arc(b, g)
                if ib != ia:
                    lo, hi = a, b
                    while hi - lo > GRAHA_NAKSHATRA_RESOLUTION:
                        mid = (lo + hi) / 2
                        if arc(mid, g) == ia:
                            lo = mid
                        else:
                            hi = mid
                    t = (lo + hi) / 2
                    if start_jd < t < end_jd:
                        out.append((t, g, ia, ib))
                a, ia = b, ib
    out.sort()
    return out


def graha_nakshatra_index(jd, graha):
    """0 (Ashwini) .. 26 (Revati): the nakshatra ``graha`` stands in at ``jd``."""
    return int(graha_longitude(jd, graha) // NAKSHATRA_SPAN) % 27


def nakshatra_name(index):
    """The name nakshatra.Nakshatra uses for ``index`` ("Purva Phalguni" for 10)."""
    from .nakshatra import Nakshatra
    return Nakshatra.index_to_name[index % 27]


def graha_nakshatras_at(jd, grahas=GRAHAS):
    """{graha: nakshatra name} at the UT Julian day ``jd``."""
    return {g: nakshatra_name(graha_nakshatra_index(jd, g)) for g in grahas}


def graha_nakshatra_changes(start_jd, end_jd, grahas=GRAHAS):
    """Every instant in (start_jd, end_jd) at which one of ``grahas`` changes
    nakshatra, in time order, within a minute: [(jd, graha, from, to)], the
    nakshatras by name. graha_boundary_crossings() at the 27 equal boundaries."""
    name = lambda deg: nakshatra_name(int(round(deg / NAKSHATRA_SPAN)))  # noqa: E731
    return [(t, g, name(a), name(b)) for t, g, a, b in
            graha_boundary_crossings(start_jd, end_jd, grahas, NAKSHATRA_BOUNDARIES)]
