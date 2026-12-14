import datetime
import json

from .ephemeris import get_planet_position, calculate_lagna
from .panchang import Panchang
from .nakshatra import Nakshatra
from muhurat_core.generic.place import Place
from .astro_rules import PlanetDictionary, owns_sign
from .combustion import is_combust
from muhurat_core.generic.location import julian_to_local
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")


SIGNS = [
    {'name': 'Aries',       'zodiac_sign_number': 1,  'sign lord': {'Mars'}},
    {'name': 'Taurus',      'zodiac_sign_number': 2,  'sign lord': {'Venus'}},
    {'name': 'Gemini',      'zodiac_sign_number': 3,  'sign lord': {'Mercury'}},
    {'name': 'Cancer',      'zodiac_sign_number': 4,  'sign lord': {'Moon'}},
    {'name': 'Leo',         'zodiac_sign_number': 5,  'sign lord': {'Sun'}},
    {'name': 'Virgo',       'zodiac_sign_number': 6,  'sign lord': {'Mercury'}},
    {'name': 'Libra',       'zodiac_sign_number': 7,  'sign lord': {'Venus'}},
    {'name': 'Scorpio',     'zodiac_sign_number': 8,  'sign lord': {'Mars', 'Ketu'}},
    {'name': 'Sagittarius', 'zodiac_sign_number': 9,  'sign lord': {'Jupiter'}},
    {'name': 'Capricorn',   'zodiac_sign_number': 10, 'sign lord': {'Saturn'}},
    {'name': 'Aquarius',    'zodiac_sign_number': 11, 'sign lord': {'Saturn', 'Rahu'}},
    {'name': 'Pisces',      'zodiac_sign_number': 12, 'sign lord': {'Jupiter'}},
]

PLANET_ASPECTS = {
    'Sun': [7],
    'Moon': [7],
    'Mercury': [7],
    'Venus': [7],
    'Mars': [4, 7, 8],
    'Jupiter': [5, 7, 9],
    'Saturn': [3, 7, 10],
    'Rahu': [5, 7, 9],
    'Ketu': [5, 7, 9],
}

PLANETS_ORDER = ["Asc", "Sun", "Moon", "Mars", "Mercury", "Jupiter",
                 "Venus", "Saturn", "Rahu", "Ketu"]

_planet_dict = PlanetDictionary()


class Kundali:
    """Represents a Kundali (Vedic astrology chart) """

    def __init__(self, jd, pchg: Panchang=None, place:Place = None):
        if isinstance(pchg, Panchang):
            tz = pchg.ret_timezone()
            latitude, longitude = pchg.placeTime.ret_lat_long()
        elif isinstance(place, Place):
            tz = place.ret_timezone()
            latitude, longitude = place.ret_lat_long()
        else:
            logger.error("Kundali: error in init: place/tz info missing")
            return

        self.tz = tz
        self.place = place if isinstance(place, Place) else None

        # Fetch absolute degrees (0-360) from ephemeris
        lagna_degree = calculate_lagna(jd, longitude, latitude)

        if isinstance(place, Place):
            sun_deg, sun_lat, sun_speed = get_planet_position(jd, latitude, longitude, "Sun", "full")
            moon_deg, moon_lat, moon_speed = get_planet_position(jd, latitude, longitude, "Moon", "full")
        else:
            sun_deg = pchg.ret_sun()
            moon_deg = pchg.ret_moon()
            # Panchang carries longitudes only; Surya and Chandra never
            # retrograde, so a missing speed costs nothing here.
            sun_speed = moon_speed = None
            sun_lat = moon_lat = None

        mars_deg, mars_lat, mars_speed = get_planet_position(jd, latitude, longitude, "Mars", "full")
        mercury_deg, mercury_lat, mercury_speed = get_planet_position(jd, latitude, longitude, "Mercury", "full")
        venus_deg, venus_lat, venus_speed = get_planet_position(jd, latitude, longitude, "Venus", "full")
        jupiter_deg, jupiter_lat, jupiter_speed = get_planet_position(jd, latitude, longitude, "Jupiter", "full")
        saturn_deg, saturn_lat, saturn_speed = get_planet_position(jd, latitude, longitude, "Saturn", "full")
        # MEAN_NODE, not TRUE_NODE. The Lahiri panchang tradition this stack
        # follows (swe.SIDM_LAHIRI everywhere) tabulates the MEAN lunar node;
        # the osculating "true" node librates up to 1.77 deg away from it and
        # is in direct motion about a quarter of the time, which contradicts
        # retrograde.py's "Rahu and Ketu are perpetually retrograde".
        # Swiss Ephemeris has no south-node body: Ketu is exactly the opposite
        # point (swe_nod_aps returns the descending node at exactly +180).
        rahu_deg, rahu_lat, rahu_speed = get_planet_position(jd, latitude, longitude, "Rahu", "full")
        ketu_deg = (rahu_deg + 180) % 360

        planet_positions = {
            'Asc':     lagna_degree,
            'Sun':     sun_deg,
            'Moon':    moon_deg,
            'Mars':    mars_deg,
            'Mercury': mercury_deg,
            'Venus':   venus_deg,
            'Jupiter': jupiter_deg,
            'Saturn':  saturn_deg,
            'Rahu':    rahu_deg,
            'Ketu':    ketu_deg,
        }

        planet_speeds = {
            'Sun':     sun_speed,
            'Moon':    moon_speed,
            'Mars':    mars_speed,
            'Mercury': mercury_speed,
            'Venus':   venus_speed,
            'Jupiter': jupiter_speed,
            'Saturn':  saturn_speed,
            # The nodes' speed is reported negative; the flag is fixed by
            # convention anyway (see _resolve_retrograde).
            'Rahu':    rahu_speed,
            'Ketu':    rahu_speed,
        }

        planet_latitudes = {
            'Sun':     sun_lat,
            'Moon':    moon_lat,
            'Mars':    mars_lat,
            'Mercury': mercury_lat,
            'Venus':   venus_lat,
            'Jupiter': jupiter_lat,
            'Saturn':  saturn_lat,
            # The nodes are points on the ecliptic; their latitude is zero by
            # definition, and Ketu is the opposite point.
            'Rahu':    rahu_lat,
            'Ketu':    rahu_lat,
        }

        self._build_chart_from_positions(planet_positions, planet_speeds,
                                         planet_latitudes)

    @staticmethod
    def _resolve_retrograde(planet, speed):
        """Return True/False/None for a planet's retrograde (vakri) state.

        Retrogression is read from the ephemeris' longitude speed -- the
        Swiss Ephemeris returns it as xx[3] under SEFLG_SPEED, in degrees
        per day, negative when the apparent geocentric motion is westward.

        Three fixed cases override the speed:
          * Asc is not a body and has no motion of its own -> None.
          * Surya and Chandra never retrograde -> False.
          * Rahu and Ketu are perpetually retrograde by convention (see
            retrograde.py); with the MEAN node their speed is always
            negative anyway -> True.

        A planet whose speed was not supplied returns None, NOT False:
        "we did not measure" must not read as "it is direct".
        """
        if planet == 'Asc':
            return None
        if planet in ('Rahu', 'Ketu'):
            return True
        if planet in ('Sun', 'Moon'):
            return False
        if speed is None:
            return None
        return speed < 0

    def _upd_planet(self, planet, degree, lagna_sign_num):
        """Place a planet into self.houses and self.planet_data given its absolute degree."""
        sign_num = int(degree // 30)
        house = (sign_num - lagna_sign_num) % 12 + 1
        nak = Nakshatra(degree)

        self.houses[f"House {house}"]['planets'].append({
            'name': planet,
            'degree': degree % 30,
            'nakshatra': nak.get_nakshatra(),
            'nakshatra pada': nak.get_nakshatra_pada(),
            'nakshatra fraction': nak.get_nak_fraction(),
        })

        self.planet_data[planet]['house number'] = house
        self.planet_data[planet]['degree'] = degree % 30
        self.planet_data[planet]['abs degree'] = degree
        if planet != 'Asc':
            self.planet_data[planet]['dignity'] = _planet_dict.get_dignity(planet, SIGNS[sign_num]['name'])
            # Swakshetra is a separate fact from `dignity`, which is a single
            # string and cannot carry both: Mercury in Virgo reports 'exalted'
            # and Rahu in Aquarius 'friend', yet both own the sign. See
            # astro_rules.OWN_SIGNS, which mirrors va:hasOwnSign in the graph.
            self.planet_data[planet]['own sign'] = owns_sign(planet, SIGNS[sign_num]['name'])
        self.planet_data[planet]['sign'] = SIGNS[sign_num]
        self.planet_data[planet]['retrograde'] = self._resolve_retrograde(
            planet, self.planet_speeds.get(planet))
        if planet != 'Asc':
            self.planet_data[planet]['latitude'] = self.planet_latitudes.get(planet)
        self.planet_data[planet]['nakshatra']['name'] = nak.get_nakshatra()
        self.planet_data[planet]['nakshatra']['pada'] = nak.get_nakshatra_pada()
        self.planet_data[planet]['nakshatra']['fraction'] = nak.get_nak_fraction()

        return house

    def _upd_aspects(self, planet, house, aspect):
        """Append an aspect from `planet` (in `house`) to the house `aspect` positions away."""
        aspect_house = (house + aspect - 1) % 12
        aspect_house = aspect_house if aspect_house != 0 else 12

        self.houses[f"House {aspect_house}"]['aspects'].append({
            'name': planet,
            'aspect': aspect,
        })

    def _build_chart_from_positions(self, planet_positions, planet_speeds=None,
                                    planet_latitudes=None):
        """Populate self.houses and self.planet_data from {planet_name: absolute_degree}.
        Must include 'Asc' plus the 9 planets.

        planet_speeds is an optional {planet_name: longitude_speed_deg_per_day}
        mapping used to set each planet's 'retrograde' flag. Planets missing
        from it get retrograde=None (unknown), not False.

        planet_latitudes is {planet_name: ecliptic latitude in degrees}. It is
        what makes graha yuddha answerable: without it every 'planetary war'
        flag stays None, because a war is a real angular separation and
        longitude alone cannot decide one."""
        self.planet_speeds = dict(planet_speeds or {})
        self.planet_latitudes = dict(planet_latitudes or {})
        self.houses = {
            f'House {h}': {'sign': None, 'planets': [], 'aspects': []}
            for h in range(1, 13)
        }

        self.planet_data = {
            planet: {
                "house number": None,
                "sign": None,
                "degree": None,
                "dignity": None,
                "own sign": None,
                "latitude": None,
                "retrograde": None,
                "combust": None,
                "planetary war": None,
                "nakshatra": {"name": None, "pada": None},
                "aspects": {},
                "position from": {},
            }
            for planet in PLANETS_ORDER
        }

        lagna_degree = planet_positions['Asc']
        lagna_sign_num = int(lagna_degree // 30)

        for h in range(1, 13):
            sign_num = (lagna_sign_num + h - 1) % 12
            self.houses[f"House {h}"]['sign'] = SIGNS[sign_num]

        self._upd_planet('Asc', lagna_degree, lagna_sign_num)

        for planet in PLANETS_ORDER[1:]:
            if planet not in planet_positions:
                continue
            house = self._upd_planet(planet, planet_positions[planet], lagna_sign_num)
            for aspect in PLANET_ASPECTS.get(planet, []):
                self._upd_aspects(planet, house, aspect)

        self._upd_combustion(planet_positions)
        self._upd_planetary_war()

        planets = list(self.planet_data.keys())
        for p1 in planets:
            house_num = self.planet_data[p1]["house number"]
            self.planet_data[p1]["aspects"] = self.houses[f"House {house_num}"]["aspects"]

            for p2 in planets:
                if p1 == p2:
                    continue
                house_p1 = self.planet_data[p1]["house number"]
                house_p2 = self.planet_data[p2]["house number"]
                relative_pos = (house_p1 - house_p2) % 12 + 1
                if relative_pos == 1:
                    degree_diff = (self.planet_data[p1]["degree"] - self.planet_data[p2]["degree"]) % 360
                    self.planet_data[p1]["position from"][p2] = {
                        "relative position": relative_pos,
                        "degree difference": degree_diff,
                    }
                else:
                    self.planet_data[p1]["position from"][p2] = {"relative position": relative_pos}

    def _upd_combustion(self, planet_positions):
        """Set each graha's `combust` flag from its arc to the Sun.

        RASI-SCOPED. A varga chart's degrees are a positional transform, not
        real longitudes, so the arc to the Sun in a D9 carries no combustion
        meaning -- from_divisional_of overwrites these with the parent's
        readings rather than letting a fake degree decide.

        Asc keeps None (not a body). Surya and the nodes are not subject to
        combustion, and is_combust returns False for them -- that False is the
        answer, not a gap.
        """
        sun_degree = planet_positions.get('Sun')
        if sun_degree is None:
            return
        for planet, data in self.planet_data.items():
            if planet == 'Asc' or data.get('abs degree') is None:
                continue
            data['combust'] = is_combust(
                planet, sun_degree, data['abs degree'],
                bool(data.get('retrograde')),
            )

    def _upd_planetary_war(self):
        """Flag each graha that is in a graha yuddha.

        Needs latitude: the flag stays None for every graha when no latitudes
        were supplied, because "we could not measure the separation" is not the
        same answer as "no war". A body that cannot fight reports False.
        """
        from .planetarywar import war_map
        positions = {}
        for planet, data in self.planet_data.items():
            if planet == 'Asc' or data.get('abs degree') is None:
                continue
            lat = data.get('latitude')
            if lat is None:
                return                      # unanswerable; leave every flag None
            positions[planet] = (data['abs degree'], lat)
        for planet, at_war in war_map(positions).items():
            self.planet_data[planet]['planetary war'] = at_war

    @classmethod
    def from_positions(cls, planet_positions, tz, place=None, planet_speeds=None,
                       planet_latitudes=None):
        """Build a Kundali from precomputed planet positions, bypassing ephemeris.

        Args:
            planet_positions: dict {planet_name: absolute_degree (0-360)}, must include 'Asc'.
            tz: timezone string.
            place: optional Place object.
            planet_speeds: optional {planet_name: longitude speed deg/day},
                used only to set the 'retrograde' flag.
            planet_latitudes: optional {planet_name: ecliptic latitude},
                used to decide graha yuddha.
        """
        instance = object.__new__(cls)
        instance.tz = tz
        instance.place = place
        instance._build_chart_from_positions(planet_positions, planet_speeds,
                                             planet_latitudes)
        return instance

    @classmethod
    def from_divisional_of(cls, natal_kundali, varga_n):
        """Build a Kundali representing the D{varga_n} chart of `natal_kundali`.

        Each planet's natal sign + degree-within-sign is mapped to a divisional sign
        per the rule for varga_n (see muhurat_core/astrology/varga.py). The planet is
        placed at 15° (mid-sign) of its divisional sign — degree-within-divisional-sign
        is not classically defined for varga charts, so nakshatra/dignity fields on
        the resulting Kundali should not be relied on for divisional interpretation.
        """
        from .varga import divisional_sign, SUPPORTED_VARGAS
        if varga_n not in SUPPORTED_VARGAS:
            raise ValueError(f"Unsupported varga: D{varga_n}. Supported: {SUPPORTED_VARGAS}")
        if varga_n == 1:
            return natal_kundali

        divisional_positions = {}
        for planet, data in natal_kundali.planet_data.items():
            natal_sign_idx = data['sign']['zodiac_sign_number'] - 1
            natal_deg_within = data['degree']
            div_sign_idx = divisional_sign(natal_sign_idx, natal_deg_within, varga_n)
            divisional_positions[planet] = div_sign_idx * 30 + 15.0

        divisional = cls.from_positions(
            divisional_positions,
            natal_kundali.tz,
            getattr(natal_kundali, 'place', None),
            # Retrogression is a property of the moment, not of the varga:
            # a planet vakri in the rashi chart is vakri in every divisional.
            getattr(natal_kundali, 'planet_speeds', None),
            # Latitude belongs to the real sky, not to a varga's transformed
            # degrees, so it is carried over rather than recomputed.
            getattr(natal_kundali, 'planet_latitudes', None),
        )
        # A chart rebuilt by from_transfer_dict keeps its resolved flags but
        # not the speeds they came from. Carry the flags across so a
        # divisional chart never downgrades a known-vakri planet to unknown.
        for planet, data in natal_kundali.planet_data.items():
            if planet not in divisional.planet_data:
                continue
            if data.get('retrograde') is not None:
                divisional.planet_data[planet]['retrograde'] = data['retrograde']
            # Combustion is a rasi fact; the divisional's own arc to the Sun is
            # meaningless, so the parent's reading replaces it outright. A war
            # is settled once astronomically and its effect is felt in every
            # varga, so it carries over the same way.
            divisional.planet_data[planet]['combust'] = data.get('combust')
            divisional.planet_data[planet]['planetary war'] = data.get('planetary war')
        return divisional

    def relative_to(self, reference):
        """Recast this chart with `reference`'s house as the 1st house.

        Wherever `reference` sits BECOMES the ascendant: the new chart's Asc
        carries that graha's sign and degree, and its sign is the 1st house.
        The other bodies keep the sign and degree they already hold -- nothing
        moves through the zodiac -- but their house numbers are recounted, so a
        Moon in the 4th becomes the 1st and the wheel rotates with it: 5->2,
        6->3, ... 12->9, 1->10, 2->11, 3->12. House signs, aspects and the
        'position from' table are rebuilt to match.

        This is the standard "chart from X" of Vedic practice -- Chandra lagna
        when reference is the Moon, the frame the Chandra yogas
        (Sunapha/Anapha/Durudhara/Kemadruma/Adhi) are reckoned in, and equally
        a dasha-lord or Rahu lagna. The rashi ascendant is NOT carried over as
        a separate body: the reference replaces it.

        Args:
            reference (str): a key of planet_data -- 'Moon', 'Rahu', 'Asc', ...

        Returns:
            Kundali: a new chart. The original is untouched.

        Raises:
            ValueError: if `reference` is not a body of this chart, or has no
                position in it.
        """
        if reference not in self.planet_data:
            raise ValueError(
                f"Unknown reference point {reference!r}. Expected one of: "
                f"{', '.join(PLANETS_ORDER)}."
            )
        ref = self.planet_data[reference]
        if ref.get('abs degree') is None or not ref.get('sign'):
            raise ValueError(
                f"{reference} has no position in this chart, so it cannot be a "
                "reference point."
            )

        positions = {p: d['abs degree'] for p, d in self.planet_data.items()
                     if d.get('abs degree') is not None}
        # The reference IS the ascendant of the recast chart.
        positions['Asc'] = ref['abs degree']
        recast = Kundali.from_positions(
            positions, self.tz, getattr(self, 'place', None),
            getattr(self, 'planet_speeds', None),
            getattr(self, 'planet_latitudes', None),
        )
        # Same reason as from_divisional_of: a chart restored from a transfer
        # dict keeps its resolved retrograde flags but not the speeds behind
        # them, and re-referencing must not downgrade a known-vakri planet.
        for planet, data in self.planet_data.items():
            if data.get('retrograde') is not None and planet in recast.planet_data:
                recast.planet_data[planet]['retrograde'] = data['retrograde']
        return recast

    def get_kundali(self):
        """
        Returns dictionary with:
        - Sign information (name and number)
        - Planets placed in each house (with degree, nakshatra, and pada)
        - Planetary aspects to each house
        """
        return self.houses

    def get_planet_details(self):
        """
        Returns dictionary with:
        - Sign information (name and number)
        - Planets placed in each house (with degree, nakshatra, and pada)
        - Planetary aspects to each house
        """
        return self.planet_data

    def get_kundali_natural_language(self, kundali_data=None):
        """
        Constructs a natural language string for the kundali for LLM intake

        Args:
            kundali_data (dict, optional): Kundali data dict. If None, uses self.get_kundali()

        Returns:
            str: Natural language description of the kundali
        """
        if kundali_data is None:
            kundali_data = self.get_kundali()

        house_descriptions = []

        for house_num in range(1, 13):
            house_key = f"House {house_num}"
            house_info = kundali_data[house_key]

            # Basic house and sign info
            sign_name = house_info['sign']['name']
            description = f"House {house_num} is {sign_name}"

            # Add planets if any
            if house_info['planets']:
                planet_names = []
                for planet in house_info['planets']:
                    planet_names.append(f"{planet['name']} at {planet['degree']:.1f}°")
                description += f" with {', '.join(planet_names)}"

            # Add aspects if any
            if house_info['aspects']:
                aspect_names = []
                for aspect in house_info['aspects']:
                    aspect_names.append(f"{aspect['name']}")
                description += f" and is aspected by {', '.join(aspect_names)}"

            description += "."
            house_descriptions.append(description)

        return " ".join(house_descriptions)


class PersonKundali(Kundali):
    """Extension of Kundali for personal horoscope with Vimshottari dasha calculations"""

    def __init__(self, birth_year, birth_month, birth_day,birth_hour, birth_minute, birth_second,place_of_birth, state, country):
        """Initialize PersonKundali by calling parent Kundali class initialization"""
        from muhurat_core.generic.location import get_julian_day

        logger.info("creating kundali")

        # Create birth place object
        birth_place = Place(place_of_birth, state, country)

        # Create birth datetime
        birth_time = datetime.datetime(
            birth_year, birth_month, birth_day,
            birth_hour or 12, birth_minute or 0, birth_second or 0
        )

        # Convert to UTC and get Julian date
        from muhurat_core.generic.location import local_to_utc
        birth_utc = local_to_utc(birth_time, birth_place.ret_timezone())
        birth_jd = get_julian_day(birth_utc)

        super().__init__(birth_jd, None, birth_place)

        # Store the birth details for later use
        self.birth_jd = birth_jd
        self.place = birth_place
        self.mahadasha_periods = None
        from .varga import SUPPORTED_VARGAS
        self.divisional_charts = {n: None for n in SUPPORTED_VARGAS if n != 1}

    def eval_suitability(self,pchg_list,tag=""):

        pchg_list_upd = []

        for i, panchang_entry in enumerate(pchg_list):
            score = 0

            jd_start = panchang_entry[0]
            jd_end = panchang_entry[1]
            pchg = panchang_entry[2]
            current_score = panchang_entry[3]
            description = panchang_entry[4]

            kundali_bala_descriptions = []

            if tag != "" :
                prefix = tag + "-"
            else:
                prefix = ""

            try:
                from muhurat_core.interpretation.bala import (
                    chandra_bala_from_birth, tara_bala_from_birth)
                chandra_bala_result = chandra_bala_from_birth(pchg, self)
                if chandra_bala_result:
                    position_from_birth, indication = chandra_bala_result
                    is_favorable = indication['is_auspicious']

                    if not is_favorable:
                        score -= 10
                        kundali_bala_descriptions.append(
                            f"{prefix}Chandra Bala: Position {position_from_birth} ({indication['label']}) "
                            f"- Unfavorable (-10 points) {indication['reason']}, {indication['effect']}")
                    else:
                        kundali_bala_descriptions.append(
                            f"{prefix}Chandra Bala: Position {position_from_birth} ({indication['label']}) "
                            f"- Favourable {indication['reason']}, {indication['effect']}")

                # Calculate Tara Bala
                tara_bala_result = tara_bala_from_birth(pchg, self)
                if tara_bala_result:
                    tara_bala, tara_name, is_favorable, indication, _turn = tara_bala_result
                    if is_favorable == "Auspicious":
                        score += 5
                    elif is_favorable == "Inauspicious":
                        score -= 5
                    kundali_bala_descriptions.append(
                        f"{prefix}Tara Bala: {tara_name} Tara - {is_favorable}: {indication}")

                description = description + "\n" + "\n".join(kundali_bala_descriptions)
                current_score += score

                pchg_entry = (jd_start,
                              jd_end,
                              pchg,
                              current_score,
                              description)

                pchg_list_upd.append(pchg_entry)

            except Exception as e:
                logger.error(f"Error calculating birth-based factors: {str(e)}")
                return pchg_list
        # Sort pchg_list by score in descending order
        pchg_list_upd.sort(key=lambda x: x[3], reverse=True)  # x[3] is the score in the tuple
        return pchg_list_upd

    def get_mahadasha_periods(self, start_date=None, end_date=None):
        """
        Return Mahadasha periods for this person's lifetime, with sub-periods
        computed on demand when a date range is provided.

        Populates self.mahadasha_periods (Mahadasha-only, no sub-periods) on first
        call. Without a date range, returns that lightweight list directly.

        With a date range, finds overlapping Mahadasha periods (including any period
        that contains start_date or end_date) and returns them with full Antardasha
        and Pratyantar Dasha sub-periods.

        Args:
            start_date (datetime.date or datetime.datetime, optional)
            end_date   (datetime.date or datetime.datetime, optional)

        Returns:
            list[dict]: Without date range — 'level', 'planet', 'start_date', 'end_date'.
                        With date range  — same plus 'antardashas' with nested 'pratyantar_dashas'.
        """
        if self.mahadasha_periods is None:
            from muhurat_core.generic.location import julian_to_local
            birth_local = julian_to_local(self.birth_jd, self.tz)
            # 21-yr pre-birth buffer covers the longest possible first dasha (Venus = 20 yrs)
            cycle_start = birth_local - datetime.timedelta(days=21 * 365.25)
            cycle_end   = birth_local + datetime.timedelta(days=120 * 365.25)
            all_dasha = self.calculate_vimshottari_dasha(cycle_start, cycle_end)
            self.mahadasha_periods = [
                {
                    'level':      entry['level'],
                    'planet':     entry['planet'],
                    'start_date': entry['start_date'],
                    'end_date':   entry['end_date'],
                }
                for entry in all_dasha
            ]

        if start_date is None and end_date is None:
            return list(self.mahadasha_periods)

        def to_str(d):
            if isinstance(d, (datetime.datetime, datetime.date)):
                return d.strftime("%Y-%m-%d")
            raise TypeError(f"Expected date or datetime, got {type(d)}")

        start_str = to_str(start_date) if start_date is not None else None
        end_str   = to_str(end_date)   if end_date   is not None else None

        # ISO 8601 string comparison is lexicographically identical to chronological order
        matching = []
        for entry in self.mahadasha_periods:
            if start_str and entry['end_date'] < start_str:
                continue
            if end_str and entry['start_date'] > end_str:
                continue
            matching.append(entry)

        if not matching:
            return []

        # For each matched Mahadasha, recompute with its own boundaries so that
        # Antardasha and Pratyantar Dasha sub-periods are always complete.
        result = []
        for maha in matching:
            maha_start_dt = datetime.datetime.strptime(maha['start_date'], "%Y-%m-%d")
            maha_end_dt   = datetime.datetime.strptime(maha['end_date'],   "%Y-%m-%d")
            dasha_detail  = self.calculate_vimshottari_dasha(maha_start_dt, maha_end_dt)
            for entry in dasha_detail:
                if entry['planet'] == maha['planet']:
                    result.append(entry)
                    break

        return result

    def get_divisional_chart(self, n):
        """Return the Dn divisional chart as a Kundali instance, computing it lazily.

        n=1 returns self (the natal chart). Subsequent calls with the same n return
        the cached chart. Raises ValueError for unsupported varga numbers.
        """
        from .varga import SUPPORTED_VARGAS
        if n not in SUPPORTED_VARGAS:
            raise ValueError(f"Unsupported varga D{n}. Supported: {SUPPORTED_VARGAS}")
        if n == 1:
            return self
        if self.divisional_charts[n] is None:
            self.divisional_charts[n] = Kundali.from_divisional_of(self, n)
        return self.divisional_charts[n]

    def calculate_vimshottari_dasha(self, start_date, end_date):
        """
        Calculate Vimshottari dasha periods within a given date range

        Args:
            start_date (datetime): Start date for the desired time window
            end_date (datetime): End date for the desired time window

        Returns:
            list: Dictionary of dasha periods that overlap with the given range
        """
        # Vimshottari dasha planet sequence and their periods (in years)
        vimshottari_sequence = [
            {"planet": "Ketu", "years": 7},
            {"planet": "Venus", "years": 20},
            {"planet": "Sun", "years": 6},
            {"planet": "Moon", "years": 10},
            {"planet": "Mars", "years": 7},
            {"planet": "Rahu", "years": 18},
            {"planet": "Jupiter", "years": 16},
            {"planet": "Saturn", "years": 19},
            {"planet": "Mercury", "years": 17}
        ]

        # Total cycle length in years
        total_cycle = sum(planet["years"] for planet in vimshottari_sequence)

        # Get Moon's absolute position (0-360 degrees)
        moon_sign = self.planet_data["Moon"]["sign"]["name"]
        moon_degree = self.planet_data["Moon"]["abs degree"]

        # Get nakshatra details
        nakshatra_obj = Nakshatra(moon_degree)
        nakshatra_lord = nakshatra_obj.lord
        nakshatra_fraction = nakshatra_obj.nakshatra_fraction

        # Find the starting planet in the sequence
        start_planet_index = 0
        for i, planet_info in enumerate(vimshottari_sequence):
            if planet_info["planet"] == nakshatra_lord:
                start_planet_index = i
                break

        birth_date = julian_to_local(self.birth_jd, self.tz)

        # Calculate elapsed time of the first dasha
        first_dasha_total_days = vimshottari_sequence[start_planet_index]["years"] * 365.25
        first_dasha_elapsed_days = first_dasha_total_days * nakshatra_fraction

        # Initialize the current dasha start date
        current_date = birth_date - datetime.timedelta(days=first_dasha_elapsed_days)

        # Initialize results list
        dasha_periods = []

        # Calculate Mahadashas
        i = start_planet_index
        while current_date <= end_date:
            mahadasha_planet = vimshottari_sequence[i]["planet"]
            mahadasha_years = vimshottari_sequence[i]["years"]
            mahadasha_days = mahadasha_years * 365.25

            mahadasha_start = current_date
            mahadasha_end = current_date + datetime.timedelta(days=mahadasha_days)

            # Skip if this Mahadasha ends before our range starts
            if mahadasha_end < start_date:
                current_date = mahadasha_end
                i = (i + 1) % len(vimshottari_sequence)
                continue

            # Skip if this Mahadasha starts after our range ends
            if mahadasha_start > end_date:
                break

            # Initialize Mahadasha entry
            mahadasha_entry = {
                "level": "Mahadasha",
                "planet": mahadasha_planet,
                "start_date": mahadasha_start.strftime("%Y-%m-%d"),
                "end_date": mahadasha_end.strftime("%Y-%m-%d"),
                "antardashas": []
            }

            # Calculate Antardashas if Mahadasha overlaps with our range
            if mahadasha_start <= end_date and mahadasha_end >= start_date:
                antardasha_current = mahadasha_start

                # Loop through all possible Antardasha planets
                for j in range(len(vimshottari_sequence)):
                    antardasha_index = (i + j) % len(vimshottari_sequence)
                    antardasha_planet = vimshottari_sequence[antardasha_index]["planet"]
                    antardasha_years = vimshottari_sequence[antardasha_index]["years"]

                    # Antardasha duration is proportional to its years in the cycle
                    antardasha_days = (antardasha_years / total_cycle) * mahadasha_days

                    antardasha_start = antardasha_current
                    antardasha_end = antardasha_current + datetime.timedelta(days=antardasha_days)

                    # Skip if this Antardasha ends before our range starts
                    if antardasha_end < start_date:
                        antardasha_current = antardasha_end
                        continue

                    # Skip if this Antardasha starts after our range ends
                    if antardasha_start > end_date:
                        break

                    # Initialize Antardasha entry
                    antardasha_entry = {
                        "level": "Antardasha",
                        "planet": antardasha_planet,
                        "start_date": antardasha_start.strftime("%Y-%m-%d"),
                        "end_date": antardasha_end.strftime("%Y-%m-%d"),
                        "pratyantar_dashas": []
                    }

                    # Calculate Pratyantar dashas if Antardasha overlaps with our range
                    pratyantar_current = antardasha_start

                    # Loop through all possible Pratyantar planets
                    for k in range(len(vimshottari_sequence)):
                        pratyantar_index = (antardasha_index + k) % len(vimshottari_sequence)
                        pratyantar_planet = vimshottari_sequence[pratyantar_index]["planet"]
                        pratyantar_years = vimshottari_sequence[pratyantar_index]["years"]

                        # Pratyantar duration is proportional to its years in the cycle
                        pratyantar_days = (pratyantar_years / total_cycle) * antardasha_days

                        pratyantar_start = pratyantar_current
                        pratyantar_end = pratyantar_current + datetime.timedelta(days=pratyantar_days)

                        # Skip if this Pratyantar ends before our range starts
                        if pratyantar_end < start_date:
                            pratyantar_current = pratyantar_end
                            continue

                        # Skip if this Pratyantar starts after our range ends
                        if pratyantar_start > end_date:
                            break

                        # Add Pratyantar entry
                        pratyantar_entry = {
                            "level": "Pratyantardasha",
                            "planet": pratyantar_planet,
                            "start_date": pratyantar_start.strftime("%Y-%m-%d"),
                            "end_date": pratyantar_end.strftime("%Y-%m-%d")
                        }

                        antardasha_entry["pratyantar_dashas"].append(pratyantar_entry)
                        pratyantar_current = pratyantar_end

                    mahadasha_entry["antardashas"].append(antardasha_entry)
                    antardasha_current = antardasha_end

                dasha_periods.append(mahadasha_entry)

            current_date = mahadasha_end
            i = (i + 1) % len(vimshottari_sequence)

        return dasha_periods

    def to_transfer_dict(self):
        """Create transfer-safe dictionary with all data needed for reconstruction"""
        return {
            'class_type': 'PersonKundali',
            'birth_details': {
                'birth_jd': self.birth_jd,
                'timezone': self.tz
            },
            'place_data': {
                'coordinates': self.place.ret_lat_long() if hasattr(self.place, 'ret_lat_long') else [0, 0],
                'timezone': self.place.ret_timezone() if hasattr(self.place, 'ret_timezone') else 'UTC',
                'city': getattr(self.place, 'city', 'Unknown'),
                'state': getattr(self.place, 'state', None),
                'country': getattr(self.place, 'country', None)
            },
            'calculated_data': {
                'planet_data': self.planet_data,
                'houses': self.houses,
                'mahadasha_periods': self.mahadasha_periods,
                'divisional_charts': {
                    n: (
                        {'planet_data': chart.planet_data, 'houses': chart.houses}
                        if chart is not None else None
                    )
                    for n, chart in self.divisional_charts.items()
                },
            },
            'metadata': {
                'created_at': datetime.datetime.now().isoformat(),
                'service_version': '2.1.0'
            }
        }

    @classmethod
    def from_transfer_dict(cls, transfer_dict):
        """Safely reconstruct PersonKundali from transfer dictionary"""
        if transfer_dict.get('class_type') != 'PersonKundali':
            raise ValueError("Invalid transfer data - not a PersonKundali")

        birth_data = transfer_dict['birth_details']
        place_data = transfer_dict['place_data']
        calculated_data = transfer_dict['calculated_data']

        # Create new instance bypassing __init__
        instance = object.__new__(cls)

        # Reconstruct Place object
        from muhurat_core.generic.place import Place
        try:
            place = Place(
                place_data.get('city', 'Unknown'),
                place_data.get('state'),
                place_data.get('country')
            )
        except Exception:
            # Fallback place reconstruction
            place = object.__new__(Place)
            place.city = place_data.get('city', 'Unknown')
            place.latitude, place.longitude = place_data.get('coordinates', [0, 0])
            place.timezone = place_data.get('timezone', 'UTC')

        # Set all essential attributes
        instance.birth_jd = birth_data['birth_jd']
        instance.tz = birth_data['timezone']
        instance.place = place
        instance.planet_data = calculated_data['planet_data']
        instance.houses = calculated_data['houses']
        instance.mahadasha_periods = calculated_data.get('mahadasha_periods', None)

        from .varga import SUPPORTED_VARGAS
        instance.divisional_charts = {n: None for n in SUPPORTED_VARGAS if n != 1}
        for raw_n, payload in (calculated_data.get('divisional_charts') or {}).items():
            if payload is None:
                continue
            n_int = int(raw_n)  # JSON keys deserialise as strings; coerce.
            chart = object.__new__(Kundali)
            chart.tz = instance.tz
            chart.place = instance.place
            chart.planet_data = payload['planet_data']
            chart.houses = payload['houses']
            instance.divisional_charts[n_int] = chart

        return instance

    def to_secure_json(self):
        """Convert to secure JSON string"""
        return json.dumps(self.to_transfer_dict())

    @classmethod
    def from_secure_json(cls, json_str):
        """Reconstruct from secure JSON string"""
        transfer_dict = json.loads(json_str)
        return cls.from_transfer_dict(transfer_dict)

