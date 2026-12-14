# Plug the planet position cache (±1 minute reuse, in memory only) into
# ephemeris. ephemeris only exposes the hook; the cache stays in this package.
from . import ephemeris as _ephemeris, position_cache as _position_cache
_ephemeris.set_position_cache(_position_cache)

# Import all astrology modules
from .panchang import Panchang
from .nakshatra import Nakshatra
from .tithi import Tithi
from .yoga import Yoga
from .karana import Karana
from .vaar import Vaar
from .hora import Hora
from .muhurat import Muhurat
from .kundali import Kundali, PersonKundali
from .chaughadi import Chaughadiya
from .month import MonthCalculator
from .samvat import Samvat
from .astro_rules import ChaughadiDict, PlanetDictionary
from .combustion import is_combust, get_combustion_status, find_combustion_exit
from .eclipse import Eclipse
from .counting import (nth_sign_from, nth_rashi_from, nth_nakshatra_from,
                       signs_at, rashis_at, position_of_sign, position_of_nakshatra)

__all__ = [
    'Panchang', 'Nakshatra', 'Tithi', 'Yoga', 'Karana', 'Vaar', 'Hora',
    'Muhurat', 'Kundali', 'PersonKundali', 'Chaughadiya', 'MonthCalculator',
    'Samvat', 'ChaughadiDict', 'PlanetDictionary',
    'is_combust', 'get_combustion_status', 'find_combustion_exit',
    'Eclipse',
    'nth_sign_from', 'nth_rashi_from', 'nth_nakshatra_from', 'signs_at',
    'rashis_at', 'position_of_sign', 'position_of_nakshatra',
]