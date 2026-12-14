"""Pick the weekday that actually governs a sunrise-to-sunrise panchang day.

`panchang_elements['vaara']` is a list of weekday segments across the day's
timeline. It should normally contain one segment spanning nearly the whole
day, but a razor-thin (sub-minute) segment can appear right at the start:
each segment's vaara is computed by an independent `Vaar(seg_start, lat,
lon)` call, which internally recomputes its own sunrise via `get_sunrise()`
rather than reusing the timeline's already-known sunrise_jd. When that
independent recomputation lands a hair after the timeline's own sunrise
segment boundary, `Vaar` rolls the weekday back by one for that sliver --
producing a spurious PREVIOUS-weekday segment ending right as the real
weekday begins.

Found via the drikpanchang.com comparison loop, 2026-09-14: Rotterdam,
2026-05-15 (a Friday) had `panchang_elements['vaara'][0]` == a ~1-minute
'Thursday' segment ending at 05:56, followed by 'Friday' for the rest of the
day. Blindly taking index [0] (the old behaviour) fed Chaughadiya
'Thursday', which silently selected THURSDAY's rahu_kaal/gulika_kaal/
yamaganda_kaal/dur_muhurat slots (each a fixed weekday -> period lookup)
instead of Friday's -- rahu_kaal came out ~4 hours off from drikpanchang.
"""


def dominant_vaara(panchang_elements: dict, default: str = "Monday") -> str:
    """The vaara segment with the longest duration -- immune to a
    sub-minute boundary artifact regardless of index position."""
    segments = panchang_elements.get("vaara") or []
    if not segments:
        return default
    longest = max(segments, key=lambda s: s.get("end_jd", 0) - s.get("start_jd", 0))
    return longest.get("name", default)
