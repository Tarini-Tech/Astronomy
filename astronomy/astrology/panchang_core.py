"""The deterministic half of a panchang calculation.

``app.py``'s ``_calculate_panchang_for_coordinates`` does two separable things:
it computes the panchang (ephemeris, element transitions, chaughadi, month
names) and it then layers an LLM energy narrative over the result. Only the
first half is deterministic, and only the first half is wanted by callers that
must not touch a model — the MCP endpoint above all, whose whole contract is
"classical computation and cited sources, nothing generated".

So the computation lives here and the narrative stays in ``app.py``:

    core, ctx = compute_panchang_core(lat, lon, date, tz, reference_datetime)

``core`` is ``{location, geopanchang_fields, panchang_data}`` — every element
and every timing the location endpoint returns, minus ``timeline_with_energy``
and ``summary``. ``ctx`` carries what the energy stage needs so ``app.py`` does
not recompute it.

Nothing in this module imports ``llm_integration``, constructs a chain, touches
``TimelineSlotEnergy``, or creates an energy job. Keep it that way — the MCP
endpoint's zero-LLM guarantee is enforced by a test that fails if this module
grows such an import.
"""
from datetime import date as _date, datetime, timedelta

from astronomy.astrology.chaughadi import Chaughadiya
from astronomy.astrology.ephemeris import (get_moonrise, get_moonset,
                                              get_sunrise, get_sunset)
from astronomy.generic.location import (get_julian_day, julian_to_local,
                                           local_to_utc)
from astronomy.generic.logging_config import get_logger
from astronomy.generic.place import Place

from astronomy.astrology.transitions import calculate_ascendant_transitions

from astronomy.astrology.timeline_builder import generate_day_timeline
from astronomy.astrology.vaara_utils import dominant_vaara

logger = get_logger("panchang-service.core")

TIME_FMT = '%d-%m-%Y %H:%M'


def resolve_timezone(latitude, longitude):
    """Timezone for a coordinate, falling back to UTC.

    TimezoneFinder is a process-shared singleton inside Place (building one
    costs ~880ms), so calling this per request is cheap.
    """
    tz = Place(latitude=latitude, longitude=longitude).ret_timezone()
    if tz is None:
        logger.warning(
            f"Could not determine timezone for ({latitude}, {longitude}), using UTC")
        return 'UTC'
    return tz


def local_midnight_jd(target_date, timezone_str):
    """Julian day of ``target_date`` 00:00 **in timezone_str**.

    The anchor every sunrise/sunset search on the MCP path starts from. What it
    must not be is ``get_julian_day(datetime.combine(target_date, min.time()))``.
    ``get_julian_day`` hands its components straight to ``swe.julday``, which is
    UT, so a naive local date anchors the search at 00:00 UT — local midnight
    only at Greenwich. ``swe.rise_trans`` returns the NEXT rise after its start
    instant, so wherever local sunrise falls before 00:00 UT (a UTC offset
    larger than the local sunrise hour: everything from Bangkok east, and in
    summer places as far west as Omsk) the search stepped over that day's
    sunrise and returned the following day's. See docs/roadmap.md.

    Localizing is unconditional, which is why it beats the tempting shortcut of
    shifting the date when the UTC offset exceeds some threshold: the safe band
    is set by the local sunrise hour, which moves with latitude and season.

    No margin is subtracted. Local midnight is the correct floor — sunrise
    always follows it — and reaching back a few hours would let a polar
    location's late-evening sunrise on the previous day win the search instead.
    """
    return get_julian_day(
        local_to_utc(datetime.combine(target_date, datetime.min.time()),
                     timezone_str).replace(tzinfo=None))


def sunrise_reference_datetime(latitude, longitude, target_date, timezone_str):
    """The instant a panchang day is read from: local sunrise + 1 second.

    One second past sunrise rather than sunrise itself, because an element
    transition landing exactly on sunrise would otherwise be ambiguous about
    which day owns it.
    """
    sunrise_jd = get_sunrise(local_midnight_jd(target_date, timezone_str),
                             latitude, longitude)
    return julian_to_local(sunrise_jd, timezone_str) + timedelta(seconds=1)


def shift_date_if_before_sunrise(latitude, longitude, target_date, time_obj,
                                 timezone_str):
    """A clock time before sunrise belongs to the previous panchang day.

    Returns the date the panchang day actually starts on. ``time_obj`` is a
    LOCAL clock time, so it is localized before being compared: both sides of
    the comparison have to be the same kind of instant. Comparing the naive
    local time against a UT sunrise put the boundary at sunrise-minus-the-UTC-
    offset — 00:59 local for IST rather than 06:29.
    """
    sunrise_jd = get_sunrise(local_midnight_jd(target_date, timezone_str),
                             latitude, longitude)
    jd_with_time = get_julian_day(
        local_to_utc(datetime.combine(target_date, time_obj),
                     timezone_str).replace(tzinfo=None))
    if jd_with_time < sunrise_jd:
        return target_date - timedelta(days=1), True
    return target_date, False


def format_jd_fields(node, timezone_str):
    """Add start_time/end_time wherever a nested node carries start_jd/end_jd.

    Best-effort and recursive: chaughadi and the inauspicious periods nest to
    different depths, and a single malformed entry should not cost the whole
    response its formatted times.
    """
    try:
        if isinstance(node, dict):
            if 'start_jd' in node and 'end_jd' in node:
                node['start_time'] = julian_to_local(
                    node['start_jd'], timezone_str).strftime(TIME_FMT)
                node['end_time'] = julian_to_local(
                    node['end_jd'], timezone_str).strftime(TIME_FMT)
            for v in node.values():
                format_jd_fields(v, timezone_str)
        elif isinstance(node, list):
            for item in node:
                format_jd_fields(item, timezone_str)
    except Exception:
        pass


def _first_name(elements, key, field='name', default='Unknown'):
    seq = elements.get(key) or []
    return seq[0].get(field, default) if seq else default


def lagna_spans(place, sunrise_jd, next_sunrise_jd, timezone_str):
    """The rashi occupying the ascendant, as spans across the panchang day.

    The lagna matters because a *shunya* (void) rashi is a shunya LAGNA: the
    ontology asserts the sign, and the application is expected to compare the
    computed ascendant against it (see va:combinesRashi's comment in
    ontology.ttl). Without this, every shunya-rashi rule is unmatchable.

    ``calculate_ascendant_transitions`` returns transition POINTS —
    ``[jd, incoming_sign, degrees_into_it]`` — not spans, so consecutive points
    are paired into spans the way ``Muhurat.calculate_muhurats`` pairs them.

    The scan starts a day BEFORE sunrise rather than at it. A scan beginning at
    sunrise cannot name the sign already in force there — its first transition
    is the one *leaving* that sign — so the opening span would be unlabelled,
    and that is up to two hours of the day. Starting a day early guarantees a
    transition precedes sunrise, so every span inside the day is bounded by a
    real transition and carries the sign that transition names. The extra day
    costs about a millisecond and the spans are clipped back to the panchang
    day before returning.
    """
    raw = calculate_ascendant_transitions(place, sunrise_jd - 1, next_sunrise_jd)
    transitions = sorted((t for t in raw if len(t) >= 2), key=lambda t: t[0])
    if not transitions:
        return []

    spans = []
    for i, t in enumerate(transitions):
        start = t[0]
        end = (transitions[i + 1][0] if i + 1 < len(transitions)
               else next_sunrise_jd)
        # Clip to the panchang day; drop anything wholly outside it.
        start, end = max(start, sunrise_jd), min(end, next_sunrise_jd)
        if end > start:
            spans.append({'start_jd': start, 'end_jd': end, 'sign': t[1]})

    for s in spans:
        s['start_time'] = julian_to_local(s['start_jd'], timezone_str).strftime(TIME_FMT)
        s['end_time'] = julian_to_local(s['end_jd'], timezone_str).strftime(TIME_FMT)
    return spans


def _month_names(latitude, longitude, sunrise_jd):
    """Amanta / purnimanta month names, anchored to sunrise.

    sunrise_jd, not the calendar date's UTC midnight: every other element is
    anchored to the location's own sunrise, and for a location far enough west
    or north the mismatch can land on the wrong side of an Adhik Maas boundary
    (found via the drikpanchang comparison loop — Rotterdam 2026-06-15 read
    'Jyeshtha (Adhik)' where the true sunrise had already moved past it).
    """
    try:
        from astronomy.astrology.month import MonthCalculator
        place_obj = Place(latitude=latitude, longitude=longitude)
        month_data = MonthCalculator(place_obj, sunrise_jd).get_month_names() or {}
        return (month_data.get('amanta', {}).get('month_name', 'Unknown'),
                month_data.get('purnimanta', {}).get('month_name', 'Unknown'))
    except Exception as e:
        logger.warning(f"Could not calculate month names: {e}")
        return 'Unknown', 'Unknown'


def compute_panchang_core(latitude, longitude, target_date, timezone_str,
                          reference_datetime=None, with_lagna=False,
                          local_day_anchor=False):
    """Every panchang element and timing for one place and day. No LLM.

    Returns ``(core, context)``.

    ``core`` is the deterministic part of the location endpoint's ``data``:

        location            {latitude, longitude, date}
        geopanchang_fields  sunrise/sunset/moonrise/moonset, amanta and
                            purnimanta month, chaughadi_table, brahma /
                            abhijit / vijaya / gaudhuli muhurat, rahu kaal,
                            gulika kaal, yamaganda kaal, dur muhurat
        panchang_data       {location, panchang_elements, yogas_doshas} — the
                            five limbs as transition lists across the
                            sunrise-to-sunrise window

    ``context`` carries the intermediates the caller's own later stages need
    (``app.py``'s energy timeline) so nothing is computed twice.

    ``with_lagna`` adds ``context['lagna_spans']`` — the ascendant sign across
    the day. Off by default so the REST path's output and cost are untouched.
    The MCP path never turns it on: ascendant-based analysis is the paid
    muhurat product and that endpoint serves free panchang, so the shunya-rashi
    rules keyed on the lagna simply do not fire there. That is a deliberate
    product boundary (see ``mcp_tools._compute``), not a missing wire.
    It lands in ``context``, never in ``core``, for the same reason: ``core`` is
    what the location endpoint returns and its shape is a published contract.

    ``local_day_anchor`` anchors the sunrise/sunset searches at the location's
    own midnight instead of 00:00 UT. Both the REST location endpoint and the
    MCP path pass True; the 00:00 UT anchor is wrong everywhere local sunrise
    precedes it and is kept only so an unmigrated caller cannot change
    behaviour silently.
    
    """
    logger.info(f"Computing panchang core for ({latitude}, {longitude}) on {target_date}")

    # The reference instant decides which panchang day this is. When the caller
    # passed one it has already been shifted for a before-sunrise time, so the
    # date is read back off it rather than off target_date.
    if isinstance(reference_datetime, datetime):
        anchor_date = reference_datetime.date()
    elif isinstance(reference_datetime, _date):
        anchor_date = reference_datetime
    else:
        anchor_date = target_date
    # ``local_day_anchor`` decides where the sunrise search starts. True anchors
    # it at LOCAL midnight, which is correct everywhere (see local_midnight_jd).
    # False keeps the historical 00:00 UT anchor, which returns the NEXT day's
    # sunrise wherever local sunrise falls before 00:00 UT — Bangkok eastwards.
    # Both callers now pass True. The default stays False only so an unmigrated
    # caller cannot silently change behaviour; it is not a correct setting for
    # anything. Cache rows written under the old anchor are still wrong and are
    # rewritten by scripts/rewrite_geopanchang_cache.py, not by this flag.
    julian_date = (local_midnight_jd(anchor_date, timezone_str)
                   if local_day_anchor else
                   get_julian_day(datetime.combine(anchor_date, datetime.min.time())))

    sunrise_jd = get_sunrise(julian_date, latitude, longitude)
    sunset_jd = get_sunset(julian_date, latitude, longitude)
    next_sunrise_jd = get_sunrise(julian_date + 1, latitude, longitude)
    prev_sunset_jd = get_sunset(julian_date - 1, latitude, longitude)
    # Searched from sunrise_jd, not from the naive UTC-midnight julian_date, so
    # we return the moonrise/moonset inside *this* sunrise-to-sunrise window
    # rather than a leftover event from the previous night.
    moonrise_jd = get_moonrise(sunrise_jd, latitude, longitude)
    moonset_jd = get_moonset(sunrise_jd, latitude, longitude)

    fmt = lambda jd: julian_to_local(jd, timezone_str).strftime(TIME_FMT)  # noqa: E731

    place = Place(latitude=latitude, longitude=longitude)
    day_timeline = generate_day_timeline(latitude, longitude, timezone_str,
                                         place, sunrise_jd, next_sunrise_jd)
    if not isinstance(day_timeline, dict):
        day_timeline = {'panchang_elements': {}, 'yogas_doshas': {}}
    # Not part of the day's panchang: per-segment facts the private backend
    # needs to add special yogas and doshas. Returned in the context.
    segments = day_timeline.pop('segments', [])
    panchang_elements = day_timeline.get('panchang_elements', {})

    # dominant_vaara(), not panchang_elements['vaara'][0]: index [0] can be a
    # spurious boundary artifact that silently selects the wrong
    # rahu_kaal / gulika_kaal / yamaganda_kaal / dur_muhurat slot.
    vaar = dominant_vaara(panchang_elements)

    chaughadi = Chaughadiya(latitude, longitude, julian_date, sunrise_jd,
                            sunset_jd, next_sunrise_jd, prev_sunset_jd, vaar)
    muhurat_data = chaughadi.muhurat_data or {}
    muhurat_types = muhurat_data.get('muhurat_types', {})
    # 'inauspicious_periods' is only ABSENT from muhurat_types when
    # Chaughadiya._calculate_single_day_muhurats caught an exception computing
    # it (chaughadi.py silently skips the whole block on error, and separately
    # returns {'error': ...} instead of muhurat_types if the day calc itself
    # failed) — a real computation failure, not "no such period today". Rahu
    # Kaal / Gulika Kaal / Yamaganda Kaal are assigned to one of the day's 8
    # segments every single day by the classical rule, so an empty result for
    # any of them is never legitimate; only that failure path produces one.
    # kaal_periods_computed distinguishes the two cases explicitly instead of
    # letting both collapse to the same empty/None shape (the bug class
    # 857d936 fixed elsewhere in this file: a silent wrong answer that looks
    # like a right one).
    kaal_periods_computed = 'inauspicious_periods' in muhurat_types
    inauspicious = muhurat_types.get('inauspicious_periods', [])
    first_of_type = lambda t: (  # noqa: E731
        next((s for s in inauspicious if s.get('type') == t), {})
        if kaal_periods_computed else None)

    amanta_month, purnimanta_month = _month_names(latitude, longitude, sunrise_jd)

    location = {
        'latitude': latitude,
        'longitude': longitude,
        'date': (target_date.isoformat() if hasattr(target_date, 'isoformat')
                 else str(target_date)),
    }
    geopanchang_fields = {
        'sunrise_time': fmt(sunrise_jd),
        'sunset_time': fmt(sunset_jd),
        'moonrise_time': fmt(moonrise_jd),
        'moonset_time': fmt(moonset_jd),
        'amanta_month': amanta_month,
        'purnimanta_month': purnimanta_month,
        'chaughadi_table': muhurat_types.get('chaughadi_table', []),
        'brahma_muhurat': muhurat_types.get('brahma_muhurat', {}),
        'abhijit_muhurat': muhurat_types.get('abhijit_muhurat', {}),
        'vijaya_muhurat': muhurat_types.get('vijaya_muhurat', {}),
        'gaudhuli_muhurat': muhurat_types.get('gaudhuli_muhurat', {}),
        'rahukaal_muhurat': first_of_type('Rahu Kaal'),
        'gulikakaal_muhurat': first_of_type('Gulika Kaal'),
        'yamagandakaal_muhurat': first_of_type('Yamaganda Kaal'),
        # A list, not an object like the other three: classical Dur Muhurat is
        # legitimately one or two periods a day (most weekdays get two; the
        # count itself varies), so there is no single slot to collapse it
        # into. Rahu/Gulika/Yamaganda are exactly one slot every day, hence
        # objects. Documented in docs/mcp-endpoint.md rather than forced into
        # a uniform shape.
        'durmuhurat_muhurat': ([s for s in inauspicious
                                if s.get('type') == 'Dur Muhurat']
                               if kaal_periods_computed else None),
        # True/False, never absent: lets a caller tell "none of the four kaal
        # periods above were computed for this day" (an internal failure)
        # apart from "computed, and empty/absent is the real answer" without
        # having to special-case None vs {} vs [] across four different keys.
        'kaal_periods_computed': kaal_periods_computed,
    }
    format_jd_fields(geopanchang_fields, timezone_str)

    core = {
        'location': location,
        'geopanchang_fields': geopanchang_fields,
        'panchang_data': {'location': location, **day_timeline},
    }
    context = {
        'segments': segments,
        'day_timeline': day_timeline,
        'muhurat_data': muhurat_data,
        'timezone_str': timezone_str,
        'sunrise_jd': sunrise_jd,
        'sunset_jd': sunset_jd,
        'next_sunrise_jd': next_sunrise_jd,
        'vaar': vaar,
        'lagna_spans': (lagna_spans(place, sunrise_jd, next_sunrise_jd,
                                    timezone_str) if with_lagna else []),
        'elements': {
            'tithi': _first_name(panchang_elements, 'tithi'),
            'nakshatra': _first_name(panchang_elements, 'nakshatra'),
            'karana': _first_name(panchang_elements, 'karana'),
            'yoga': _first_name(panchang_elements, 'yoga'),
            'vaar': vaar,
            'paksha': _first_name(panchang_elements, 'tithi', field='paksha'),
        },
    }
    return core, context


__all__ = ["TIME_FMT", "compute_panchang_core", "format_jd_fields",
           "local_midnight_jd", "resolve_timezone",
           "shift_date_if_before_sunrise", "sunrise_reference_datetime"]
