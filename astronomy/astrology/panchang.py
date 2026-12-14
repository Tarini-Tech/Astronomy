# pylint: disable=c-extension-no-member
from .ephemeris import get_planet_position
from muhurat_core.generic.place_time import PlaceTime
from .nakshatra import Nakshatra
from .tithi import Tithi
from .yoga import Yoga
from .karana import Karana
from .vaar import Vaar
import pytz
from muhurat_core.generic.place import Place
from muhurat_core.generic.location import get_julian_day, julian_to_local
from .transitions import calculate_panchang_transitions
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

class Panchang:

    def __init__(self,place,jDate):
    # calculate panchang_service given place, current time

        self.placeTime = PlaceTime(place,jDate)

        #latitude, longitude = get_lat_long (place.city, place.state, place.country)
        latitude,longitude = self.placeTime.ret_lat_long()

        # get moon's position
        self.pchg_moon_position = get_planet_position(
            self.placeTime.ret_julianDay(),
            latitude,
            longitude,
            "Moon")

        # get sun's position
        self.pchg_sun_position = get_planet_position(
            self.placeTime.ret_julianDay(),
            latitude,
            longitude,
            "Sun")

        # get Nakshatra
        self.pchg_nakshatra =Nakshatra (self.pchg_moon_position)

        # get Tithi
        self.pchg_tithi = Tithi (self.pchg_moon_position,self.pchg_sun_position)

        # get Vaar
        # tz resolved once from the Place we already hold: Vaar must never
        # run its own TimezoneFinder lookup, it is built per time step.
        self.pchg_vaar = Vaar(self.placeTime.ret_julianDay(), latitude, longitude,
                              tz_name=self.placeTime.ret_timezone())

        tithi,tithi_fraction = self.pchg_tithi.get_tithi()
        # get Karana
        self.pchg_karana = Karana (tithi,tithi_fraction)

        # get Yoga
        self.pchg_yoga = Yoga(self.pchg_moon_position,self.pchg_sun_position)

        # get ascendants
        # self.pchg_asc = calculate_ascendant_transitions(self.placeTime)

    def ret_sun(self):
        return self.pchg_sun_position

    def ret_moon(self):
        return self.pchg_moon_position

    def ret_tithi(self):
        return self.pchg_tithi.get_tithi_text()

    def ret_paksha(self):
        return self.pchg_tithi.get_paksha()

    def ret_vaar(self):
        return self.pchg_vaar.get_vaar()

    def ret_nakshatra(self):
        return self.pchg_nakshatra.get_nakshatra()

    def ret_nakshatra_pada(self):
        return self.pchg_nakshatra.get_nakshatra_pada()

    def ret_karana(self):
        return self.pchg_karana.get_karana()

    def ret_yoga(self):
        return self.pchg_yoga.get_yoga()

    def ret_timezone(self):
        return self.placeTime.ret_timezone()

    def print_panchang(self):

        panchang_text = (
            f"Vaar: {self.pchg_vaar.get_vaar()} "
            f"Tithi: {self.pchg_tithi.get_tithi_text()} "
            f"Nakshatra: {self.pchg_nakshatra.get_nakshatra()} "
            f"Yoga: {self.pchg_yoga.get_yoga()} "
            f"Karana: {self.pchg_karana.get_karana()}")

        return panchang_text

        # print(f"Tithi: {self.pchg_tithi.get_tithi_text()[1],self.pchg_tithi.get_tithi_num(),round((1-self.pchg_tithi.get_tithi()[1])*100,0)} %")
        # print(f"Nakshatra: {self.pchg_nakshatra.get_nakshatra(),self.pchg_nakshatra.get_nakshatra_num()}")
        # print(f"Vaar: {self.pchg_vaar.get_vaar(),self.pchg_vaar.get_var_num()}")
        # print(f"Yoga: {self.pchg_yoga.get_yoga()}")
        # print(f"Karana: {self.pchg_karana.get_karana()}")
        # print(f"Marriage,"
        #        f"{self.pchg_vaar.get_vaar()}:{self.pchg_vaar.check_vaar_suitability("Marriage")},"
        #        f"{self.pchg_tithi.get_tithi_text()[1]} {self.pchg_tithi.get_tithi_text()[0]}:{self.pchg_tithi.check_tithi_suitability("Marriage")},"
        #        f"{self.pchg_nakshatra.get_nakshatra()[0]} Pada {self.pchg_nakshatra.get_nakshatra()[1]}:{self.pchg_nakshatra.check_nakshatra_suitability("Marriage")},"
        #        f"{self.pchg_yoga.get_yoga()}:{self.pchg_yoga.check_yoga_suitability("Marriage")},"
        #        f"{self.pchg_karana.get_karana()}:{self.pchg_karana.check_karana_suitability("Marriage")}")

        # print("Ascendant times:")
        # for row in self.pchg_asc:
        #     print(f"{row[0]} {row[1]:<15} {row[2]}:{row[3]}:{row[4]}")

    def get_moon_sign_from_position(self, moon_position):
        """
        Convert moon position in degrees to zodiac sign

        Args:
            moon_position (float): Moon position in degrees (0-360)

        Returns:
            str: Sign name (e.g., "Aries", "Taurus")
        """
        signs = [
            "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
            "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
        ]

        sign_index = int(moon_position // 30)
        return signs[sign_index]


def get_panchangs(start_dt, end_dt, place):
    """Return a flat per-segment list of panchang elements over a window.

    Facade over calculate_panchang_transitions(...): where that returns four
    parallel arrays of transition instants, this flattens them into one
    segment list an LLM or filter step can iterate naturally.

    Args:
        start_dt (datetime): tz-aware window start (local time).
        end_dt   (datetime): tz-aware window end (local time, exclusive).
        place    (Place):    location object.

    Returns:
        list[dict]: each segment has the shape
            {
                "kind": str,                  # "tithi" | "nakshatra" | "yoga" | "karana"
                "name": str,                  # e.g. "Shukla Pratipada", "Ashwini", "Vishkambha"
                "index": int,                 # 1-based ordinal within its cycle
                "start_jd_utc": float,
                "end_jd_utc": float,
                "start_local_dt": datetime,   # tz-aware
                "end_local_dt": datetime,     # tz-aware
                "vaara": str,                 # weekday name at segment start
            }
        Sorted by start_local_dt.
    """
    if not isinstance(place, Place):
        raise TypeError("get_panchangs: place must be a Place")
    if start_dt.tzinfo is None or end_dt.tzinfo is None:
        raise ValueError("get_panchangs: start_dt and end_dt must be timezone-aware")
    if end_dt <= start_dt:
        return []

    latitude, longitude = place.ret_lat_long()
    tz_name = place.ret_timezone()

    start_jd = get_julian_day(start_dt.astimezone(pytz.utc))
    end_jd = get_julian_day(end_dt.astimezone(pytz.utc))

    tithi_changes, karana_changes, yoga_changes, nak_changes = (
        calculate_panchang_transitions(place, start_jd, end_jd)
    )

    def _positions(jd):
        moon = get_planet_position(jd, latitude, longitude, "Moon")
        sun = get_planet_position(jd, latitude, longitude, "Sun")
        return moon, sun

    def _identify(kind, jd):
        """Name and 1-based cycle index of `kind` at instant `jd`."""
        moon, sun = _positions(jd)
        if kind == "tithi":
            t = Tithi(moon, sun)
            return t.get_tithi_text(), t.get_tithi_num()
        if kind == "nakshatra":
            n = Nakshatra(moon)
            return n.get_nakshatra(), n.get_nakshatra_num()
        if kind == "yoga":
            y = Yoga(moon, sun)
            return y.get_yoga(), int((moon + sun) % 360 // (360 / 27)) + 1
        if kind == "karana":
            t = Tithi(moon, sun)
            number, fraction = t.get_tithi()
            k = Karana(number, fraction)
            return k.get_karana(), int(((number - 1) * 2) + (2 if fraction >= 0.5 else 1))
        raise ValueError("unknown kind: %s" % kind)

    segments = []
    for kind, changes in (
        ("tithi", tithi_changes),
        ("karana", karana_changes),
        ("yoga", yoga_changes),
        ("nakshatra", nak_changes),
    ):
        # each entry is a single-element list holding one transition instant
        instants = [c[0] for c in changes]
        for seg_start, seg_end in zip(instants, instants[1:]):
            if seg_end <= start_jd or seg_start >= end_jd:
                continue
            # sample strictly inside the segment so a boundary instant does not
            # resolve to the neighbouring element
            name, index = _identify(kind, (seg_start + seg_end) / 2.0)
            segments.append({
                "kind": kind,
                "name": name,
                "index": index,
                "start_jd_utc": seg_start,
                "end_jd_utc": seg_end,
                "start_local_dt": julian_to_local(seg_start, tz_name),
                "end_local_dt": julian_to_local(seg_end, tz_name),
                "vaara": Vaar(seg_start, latitude, longitude,
                              tz_name=tz_name).get_vaar(),
            })

    segments.sort(key=lambda s: (s["start_local_dt"], s["kind"]))
    return segments
