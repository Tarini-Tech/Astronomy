"""
Module for calculating Amanta and Purnimanta month names
based on sun's position during amavasya and purnima
"""
from .transitions import find_tithi_transition
from .ephemeris import get_planet_position
from .tithi import Tithi
from muhurat_core.generic.place import Place
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

# English sign names in zodiac order (Aries = 0), as MonthCalculator names them.
SIGNS = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
         "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces")


def sun_sign_from_longitude(sun_position):
    """(sign_index, sign_name, degree_in_sign) for a sidereal Sun longitude.

    The sign test behind both the adhik-maas check (a lunar month whose start
    and end have the Sun in the same sign holds no sankranti) and the
    sankranti search (the instant the sign changes)."""
    sign_index = int(sun_position // 30) % 12
    return sign_index, SIGNS[sign_index], sun_position % 30


def sun_sign(julian_date, latitude=0.0, longitude=0.0):
    """The Sun's sign at ``julian_date``. Geocentric: the place does not
    change it, so callers without one pass nothing."""
    return sun_sign_from_longitude(get_planet_position(julian_date, latitude, longitude, "Sun"))


class MonthCalculator:
    """Class to calculate Amanta and Purnimanta month names"""
    
    # Dictionary mapping zodiac signs to month names
    SIGN_TO_MONTH = {
        "Aries": "Chaitra",
        "Taurus": "Vaishakha", 
        "Gemini": "Jyeshtha",
        "Cancer": "Ashadha",
        "Leo": "Shravana",
        "Virgo": "Bhadrapada",
        "Libra": "Ashwin",
        "Scorpio": "Kartika",
        "Sagittarius": "Margashirsha",
        "Capricorn": "Pausha",
        "Aquarius": "Magha",
        "Pisces": "Phalguna"
    }
    
    def __init__(self, place, current_jd):
        """
        Initialize MonthCalculator
        
        Args:
            place: Place object containing latitude and longitude
            current_jd: Current julian date
        """
        self.place = place
        self.current_jd = current_jd
        self.latitude, self.longitude = place.ret_lat_long()
        
    def get_sun_sign(self, julian_date):
        """(sign_index, sign_name, degree_in_sign) of the Sun at ``julian_date``."""
        return sun_sign(julian_date, self.latitude, self.longitude)

    def _calculate_sun_sign_from_position(self, sun_position):
        """(sign_index, sign_name, degree_in_sign) for a Sun longitude."""
        return sun_sign_from_longitude(sun_position)

    def check_adhikmas(self, start_sun_position, end_sun_position, month_name):
        """
        Check if this is an Adhikmas (intercalary month) based on Amanta month only.
        Adhikmas occurs when sun is in the same sign at start and end of Amanta month.
        If Amanta month is Adhikmas, then both Amanta and Purnimanta months are considered Adhikmas.
        
        Args:
            start_sun_position: Sun's longitude position at start of Amanta month (amavasya)
            end_sun_position: Sun's longitude position at end of Amanta month (next amavasya)
            month_name: Name of the month
            
        Returns:
            bool: True if this is an Adhikmas, False otherwise
        """
        try:
            # Get sun's sign at start and end of month using pre-calculated positions
            start_sign_index, start_sign_name, _ = self._calculate_sun_sign_from_position(start_sun_position)
            end_sign_index, end_sign_name, _ = self._calculate_sun_sign_from_position(end_sun_position)
            
            # Check if sun is in the same sign at start and end
            is_adhikmas = (start_sign_index == end_sign_index)
                
            return is_adhikmas
            
        except Exception as e:
            logger.error(f"Error checking Adhikmas: {str(e)}")
            return False
    
    def get_month_names(self):
        """
        Get both Amanta and Purnimanta month names based on sun's position, including Adhikmas detection
        
        Returns:
            dict: {
                'amanta': {
                    'month_name': str,           # Name of the Amanta month (e.g., "Magha", "Jyeshtha Adhikmas")
                    'period_start': float,        # Julian date of Shukla Pratipada (start of Amanta month)
                    'period_end': float,          # Julian date of next Shukla Pratipada (end of Amanta month)
                    'is_adhikmas': bool          # True if this is an intercalary month
                },
                'purnimanta': {
                    'month_name': str,           # Name of the Purnimanta month (e.g., "Magha", "Jyeshtha")
                    'period_start': float,       # Julian date of Krishna Pratipada (start of Purnimanta month)
                    'period_end': float,         # Julian date of next Krishna Pratipada (end of Purnimanta month)
                    'is_adhikmas': bool         # True if this is an intercalary month (same as Amanta)
                }
            }
        """
        try:
            # Find previous Shukla Pratipada and Krishna Pratipada
            shukla_pratipada_jd = find_tithi_transition(self.place, self.current_jd, "Pratipada", "Shukla", direction="previous")
            krishna_pratipada_jd = find_tithi_transition(self.place, self.current_jd, "Pratipada", "Krishna", direction="previous")
            
            if shukla_pratipada_jd is None:
                logger.error("Could not find previous Shukla Pratipada")
                return None
                
            if krishna_pratipada_jd is None:
                logger.error("Could not find previous Krishna Pratipada")
                return None
            
            # Find next Shukla Pratipada and Krishna Pratipada (end of current months)
            next_shukla_pratipada_jd = find_tithi_transition(self.place, self.current_jd, "Pratipada", "Shukla", direction="next")
            next_krishna_pratipada_jd = find_tithi_transition(self.place, self.current_jd, "Pratipada", "Krishna", direction="next")
            
            if next_shukla_pratipada_jd is None:
                logger.error("Could not find next Shukla Pratipada")
                return None
                
            if next_krishna_pratipada_jd is None:
                logger.error("Could not find next Krishna Pratipada")
                return None
            
            # OPTIMIZATION: Calculate all sun positions once to avoid redundant calculations
            # Get sun positions for all required dates
            current_sun_position = get_planet_position(self.current_jd, self.latitude, self.longitude, "Sun")
            next_shukla_pratipada_sun_position = get_planet_position(next_shukla_pratipada_jd, self.latitude, self.longitude, "Sun")
            
            # Calculate Amanta month from sun's position at END of amanta month (next Shukla Pratipada)
            amanta_sign_index, amanta_sign_name, amanta_degree = self._calculate_sun_sign_from_position(next_shukla_pratipada_sun_position)
            base_amanta_month_name = self.SIGN_TO_MONTH[amanta_sign_name]
            
            # Check for Adhikmas - only check Amanta month (Shukla Pratipada to next Shukla Pratipada)
            # If Amanta is Adhikmas, then both Amanta and Purnimanta are Adhikmas
            amanta_start_sun_position = get_planet_position(shukla_pratipada_jd, self.latitude, self.longitude, "Sun")
            
            amanta_is_adhikmas = self.check_adhikmas(amanta_start_sun_position, next_shukla_pratipada_sun_position, base_amanta_month_name)
            
            # If it's an Adhikmas, assign the NEXT month in sequence
            if amanta_is_adhikmas:
                month_names = list(self.SIGN_TO_MONTH.values())
                current_index = month_names.index(base_amanta_month_name)
                next_index = (current_index + 1) % 12  # Move back to month 1 after 12
                amanta_month_name = month_names[next_index]
            else:
                amanta_month_name = base_amanta_month_name
            
            # Purnimanta Adhikmas is the same as Amanta Adhikmas
            purnimanta_is_adhikmas = amanta_is_adhikmas

            # Get moon position for Tithi calculation
            moon_position = get_planet_position(self.current_jd, self.latitude, self.longitude, "Moon")

            # Create Tithi object to determine paksha
            tithi_obj = Tithi(moon_position, current_sun_position)
            paksha = tithi_obj.get_paksha()
                        
            # Purnimanta logic based on Amanta month and paksha
            if paksha == "Krishna":
                # For Krishna paksha, Purnimanta is the next month after Amanta
                month_names = list(self.SIGN_TO_MONTH.values())
                amanta_index = month_names.index(amanta_month_name)
                next_index = (amanta_index + 1) % 12  # Move back to month 1 after 12
                purnimanta_month_name = month_names[next_index]
            else:
                # For Shukla paksha, Purnimanta is the same as Amanta
                purnimanta_month_name = amanta_month_name
            
            # For Adhikmas cases, both Amanta and Purnimanta should use the same month
            if amanta_is_adhikmas:
                purnimanta_month_name = amanta_month_name
            
            # Add "Adhikmas" suffix to month names if applicable
            amanta_month_name = f"{amanta_month_name} Adhikmas" if amanta_is_adhikmas else amanta_month_name
            purnimanta_month_name = f"{purnimanta_month_name} Adhikmas" if purnimanta_is_adhikmas else purnimanta_month_name
            
            # Subtract 1 minute (0.000694 Julian days) from each period_end
            one_minute_in_jd = 1.0 / (24.0 * 60.0)  # 1 minute in Julian days
            
            result = {
                'amanta': {
                    'month_name': amanta_month_name,
                    'period_start': shukla_pratipada_jd,
                    'period_end': next_shukla_pratipada_jd - one_minute_in_jd,
                    'is_adhikmas': amanta_is_adhikmas
                },
                'purnimanta': {
                    'month_name': purnimanta_month_name,
                    'period_start': krishna_pratipada_jd,
                    'period_end': next_krishna_pratipada_jd - one_minute_in_jd,
                    'is_adhikmas': purnimanta_is_adhikmas
                }
            }
            
            # Log month names (already include "Adhikmas" suffix if applicable)
            logger.debug(f"Amanta: {amanta_month_name}")
            logger.debug(f"Purnimanta: {purnimanta_month_name}")
                
            return result
            
        except Exception as e:
            logger.error(f"Error calculating month names: {str(e)}")
            return None


def get_month_names(place, current_jd):
    """
    Convenience function to get both Amanta and Purnimanta month names
    
    Args:
        place: Place object containing latitude and longitude
        current_jd: Current julian date
        
    Returns:
        dict: {
            'amanta': dict,
            'purnimanta': dict
        }
    """
    calculator = MonthCalculator(place, current_jd)
    return calculator.get_month_names()
