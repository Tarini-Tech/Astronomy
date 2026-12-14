from .transitions import calculate_chaughadi_transitions
from .ephemeris import get_sunrise, get_sunset
import bisect
# Import centralized logging
from astronomy.generic.logging_config import get_logger

logger = get_logger("muhurat")

# MC 6.54: the Abhijit muhurta is not to be used on a Wednesday (Budhavara);
# on that day the 8th day muhurta is the Dur Muhurat instead.
ABHIJIT_FORBIDDEN_VAARA = "Wednesday"


def abhijit_observed(vaara):
    """False on the one weekday Abhijit is forbidden (MC 6.54)."""
    return vaara != ABHIJIT_FORBIDDEN_VAARA


def drop_forbidden_abhijit(fields, vaara):
    """A stored day's geopanchang fields with the Abhijit muhurat emptied on a
    Wednesday, for days saved before the computation knew the rule."""
    if isinstance(fields, dict) and not abhijit_observed(vaara) and fields.get("abhijit_muhurat"):
        fields["abhijit_muhurat"] = {}
    return fields


class Chaughadiya:

    def __init__(self, latitude, longitude, julian_date, sunrise_jd, sunset_jd, next_sunrise_jd, prev_sunset_jd, vaara):
        """
        Initializes the Chaughadiya for a specific date and location.

        Args:
            latitude: Latitude of the location
            longitude: Longitude of the location
            julian_date: Julian date for which to calculate muhurats
            sunrise_jd: Pre-calculated sunrise Julian date
            sunset_jd: Pre-calculated sunset Julian date
            next_sunrise_jd: Pre-calculated next day sunrise Julian date
            prev_sunset_jd: Pre-calculated previous day sunset Julian date
            vaara: Weekday name
        """
        self.latitude = latitude
        self.longitude = longitude
        self.julian_date = julian_date
        self.sunrise_jd = sunrise_jd
        self.sunset_jd = sunset_jd
        self.next_sunrise_jd = next_sunrise_jd
        self.prev_sunset_jd = prev_sunset_jd
        self.vaara = vaara
        
        # Handle case where sunset is on the next day (can happen at midnight)
        if self.sunset_jd < self.sunrise_jd:
            self.sunset_jd += 1.0
        
        # Calculate ghati length for Abhijit muhurat: (sunset - sunrise) / 15
        self.ghati_length = (self.sunset_jd - self.sunrise_jd) / 15.0

        # Calculate night_ghati_length for Gaudhuli muhurat: (next_sunrise - sunset) / 15
        self.night_ghati_length = (self.next_sunrise_jd - self.sunset_jd) / 15.0
        
        # Initialize chaughadi data (will be calculated when needed)
        self.day_chaughadi, self.night_chaughadi = [], []
        
        # Calculate all muhurat slots for this specific date
        self.muhurat_data = self._calculate_single_day_muhurats(self.sunrise_jd, julian_date)

    def _calculate_single_day_muhurats(self, sunrise_jd, jd):
        """
        Calculate all muhurat slots for a single day.
        
        Args:
            sunrise_jd: Julian date of sunrise
            jd: Julian date for the day
            
        Returns:
            dict: Dictionary containing all muhurat time slots
        """
        try:
            latitude, longitude = self.latitude, self.longitude
            vaara = self.vaara  # Use instance vaara
            
            # Initialize result
            result = {
                'date': str(jd),
                'vaara': vaara,
                'sunrise': sunrise_jd,
                'time_slots': [],
                'muhurat_types': {}
            }
            
            # Use pre-calculated sunset
            sunset_jd = self.sunset_jd
            
            # 1. Brahma Muhurat
            brahma_info = self.get_brahma_muhurat_info(sunrise_jd)
            logger.info(f"Debug: brahma_info = {brahma_info}")
            if brahma_info and brahma_info.get('is_available', False):
                brahma_slot = {
                    'type': 'Brahma Muhurat',
                    'start_jd': brahma_info['brahma_start_jd'],
                    'end_jd': brahma_info['brahma_end_jd'],
                    'duration_hours': brahma_info['duration_hours'],
                    'description': 'Auspicious time before sunrise'
                }
                result['time_slots'].append(brahma_slot)
                result['muhurat_types']['brahma_muhurat'] = brahma_slot
            
            # 2. Abhijit Muhurat -- not on a Wednesday (MC 6.54), when the
            # same 8th day muhurta is that day's Dur Muhurat (below).
            abhijit_start, abhijit_end = self.get_abhijit_muhurat(sunrise_jd)
            logger.info(f"Debug: abhijit_start = {abhijit_start}, abhijit_end = {abhijit_end}")
            if abhijit_start and abhijit_end and abhijit_observed(vaara):
                abhijit_slot = {
                    'type': 'Abhijit Muhurat',
                    'start_jd': abhijit_start,
                    'end_jd': abhijit_end,
                    'duration_hours': (abhijit_end - abhijit_start) * 24,
                    'description': 'Midday auspicious window'
                }
                result['time_slots'].append(abhijit_slot)
                result['muhurat_types']['abhijit_muhurat'] = abhijit_slot
            
            # 3. Vijaya Muhurat
            vijaya_start, vijaya_end = self.get_vijaya_muhurat(sunrise_jd)
            if vijaya_start and vijaya_end:
                vijaya_slot = {
                    'type': 'Vijaya Muhurat',
                    'start_jd': vijaya_start,
                    'end_jd': vijaya_end,
                    'duration_hours': (vijaya_end - vijaya_start) * 24,
                    'description': 'Planetary hour-based auspicious time'
                }
                result['time_slots'].append(vijaya_slot)
                result['muhurat_types']['vijaya_muhurat'] = vijaya_slot
            
            # 4. Gaudhuli Muhurat
            gaudhuli_info = self.get_gaudhuli_muhurat_info()
            if gaudhuli_info and gaudhuli_info.get('is_available', False):
                gaudhuli_slot = {
                    'type': 'Gaudhuli Muhurat',
                    'start_jd': gaudhuli_info['gaudhuli_start_jd'],
                    'end_jd': gaudhuli_info['gaudhuli_end_jd'],
                    'duration_hours': gaudhuli_info['duration_hours'],
                    'description': 'Evening twilight period'
                }
                result['time_slots'].append(gaudhuli_slot)
                result['muhurat_types']['gaudhuli_muhurat'] = gaudhuli_slot
            
            # 5. Chaughadi Table - pass pre-calculated sunrise/sunset values
            chaughadi_table = self.get_chaughadi_table(jd, latitude, longitude, 
                                                         sunrise_jd=self.sunrise_jd, 
                                                         sunset_jd=self.sunset_jd, 
                                                         next_sunrise_jd=self.next_sunrise_jd, 
                                                         prev_sunset_jd=self.prev_sunset_jd)
            if isinstance(chaughadi_table, list):
                chaughadi_slots = []
                for period in chaughadi_table:
                    chaughadi_slot = {
                        'type': f"{period['type']}",
                        'start_jd': period['start_jd'],
                        'end_jd': period['end_jd'],
                        'duration_hours': period['duration_hours'],
                        'description': f"{period['time_of_day'].capitalize()} chaughadi period",
                        'period_number': period['period']
                    }
                    chaughadi_slots.append(chaughadi_slot)
                    result['time_slots'].append(chaughadi_slot)
                result['muhurat_types']['chaughadi_table'] = chaughadi_slots
            
            # 6. Inauspicious Periods (Kaal)
            inauspicious_periods = self.get_inauspicious_periods(sunrise_jd, vaara)
            if 'error' not in inauspicious_periods:
                kaal_slots = []
                
                # Rahu Kaal
                if 'rahu_kaal' in inauspicious_periods and inauspicious_periods['rahu_kaal']:
                    rahu_info = inauspicious_periods['rahu_kaal']
                    rahu_slot = {
                        'type': 'Rahu Kaal',
                        'start_jd': rahu_info['start_jd'],
                        'end_jd': rahu_info['end_jd'],
                        'duration_hours': rahu_info['duration_hours'],
                        'description': 'Inauspicious for new ventures'
                    }
                    kaal_slots.append(rahu_slot)
                    result['time_slots'].append(rahu_slot)
                
                # Gulika Kaal
                if 'gulika_kaal' in inauspicious_periods and inauspicious_periods['gulika_kaal']:
                    gulika_info = inauspicious_periods['gulika_kaal']
                    gulika_slot = {
                        'type': 'Gulika Kaal',
                        'start_jd': gulika_info['start_jd'],
                        'end_jd': gulika_info['end_jd'],
                        'duration_hours': gulika_info['duration_hours'],
                        'description': 'Inauspicious for new work, good for spiritual practices'
                    }
                    kaal_slots.append(gulika_slot)
                    result['time_slots'].append(gulika_slot)
                
                # Yamaganda Kaal
                if 'yamaganda_kaal' in inauspicious_periods and inauspicious_periods['yamaganda_kaal']:
                    yamaganda_info = inauspicious_periods['yamaganda_kaal']
                    yamaganda_slot = {
                        'type': 'Yamaganda Kaal',
                        'start_jd': yamaganda_info['start_jd'],
                        'end_jd': yamaganda_info['end_jd'],
                        'duration_hours': yamaganda_info['duration_hours'],
                        'description': 'Very inauspicious period'
                    }
                    kaal_slots.append(yamaganda_slot)
                    result['time_slots'].append(yamaganda_slot)
                
                # Dur Muhurat
                if 'dur_muhurat' in inauspicious_periods and inauspicious_periods['dur_muhurat']:
                    dur_muhurat_periods = inauspicious_periods['dur_muhurat']
                    for i, dur_info in enumerate(dur_muhurat_periods):
                        dur_slot = {
                            'type': 'Dur Muhurat',
                            'start_jd': dur_info['start_jd'],
                            'end_jd': dur_info['end_jd'],
                            'duration_hours': dur_info['duration_hours'],
                            'description': dur_info['description']
                        }
                        kaal_slots.append(dur_slot)
                        result['time_slots'].append(dur_slot)
                
                result['muhurat_types']['inauspicious_periods'] = kaal_slots
            
            # Sort time slots by start time
            result['time_slots'].sort(key=lambda x: x.get('start_jd', 0))
            
            return result
            
        except Exception as e:
            logger.error(f"Error calculating single day muhurats: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_brahma_muhurat(self, current_sunrise_jd):
        """
        Calculate Brahma Muhurat using night_ghati method.
        start_time = next sunrise - 2 * night_ghati
        end_time = next sunrise - night_ghati
        
        Args:
            current_sunrise_jd: Julian date of current sunrise
            
        Returns:
            tuple: (brahma_start_jd, brahma_end_jd) or (None, None) if calculation fails
        """
        try:
            
            # Calculate Brahma Muhurat using ghati-based method
          
            brahma_start =  - 2 * self.night_ghati_length
            brahma_end = - self.night_ghati_length
            brahma_start_jd = self.next_sunrise_jd + brahma_start
            brahma_end_jd = self.next_sunrise_jd + brahma_end
            
            logger.debug(f"Brahma Muhurat: night_ghati_length ={self.night_ghati_length:.6f}, duration={(brahma_end_jd - brahma_start_jd)*24:.2f} hours, Start: {brahma_start_jd:.6f}, End: {brahma_end_jd:.6f}")
            
            return brahma_start_jd, brahma_end_jd
            
        except Exception as e:
            logger.error(f"Error calculating Brahma Muhurat: {str(e)}")
            return None, None

    def is_brahma_muhurat(self, jd, current_sunrise_jd):
        """
        Check if a given Julian date falls within Brahma Muhurat.
        
        Args:
            jd: Julian date to check
            current_sunrise_jd: Julian date of current sunrise
            
        Returns:
            bool: True if jd is within Brahma Muhurat, False otherwise
        """
        brahma_start, brahma_end = self.get_brahma_muhurat(current_sunrise_jd)
        
        if brahma_start is None or brahma_end is None:
            return False
            
        return brahma_start <= jd <= brahma_end

    def get_brahma_muhurat_info(self, current_sunrise_jd):
        """
        Get detailed information about Brahma Muhurat.
        
        Args:
            current_sunrise_jd: Julian date of current sunrise
            
        Returns:
            dict: Dictionary containing Brahma Muhurat information
        """
        brahma_start, brahma_end = self.get_brahma_muhurat(current_sunrise_jd)
        
        if brahma_start is None or brahma_end is None:
            return {
                'is_available': False,
                'error': 'Could not calculate Brahma Muhurat'
            }
        
        # Calculate duration in hours
        duration_hours = (brahma_end - brahma_start) * 24
        
        return {
            'is_available': True,
            'brahma_start_jd': brahma_start,
            'brahma_end_jd': brahma_end,
            'duration_hours': duration_hours
        }
    
    def get_gaudhuli_muhurat_info(self):
        """
        Get detailed information about Gaudhuli Muhurat.
        Gaudhuli starts 0.5 daytime ghati before sunset and ends 0.5 nighttime ghati after sunset.
        
        Returns:
            dict: Dictionary containing Gaudhuli Muhurat information
        """
        try:
            # Calculate daytime and nighttime ghati lengths
            day_ghati_length = self.ghati_length
            night_ghati_length = self.night_ghati_length
            
            # Gaudhuli: sunset - 0.5 * day_ghati to sunset + 0.5 * night_ghati
            gaudhuli_start_jd = self.sunset_jd - (0.5 * day_ghati_length)
            gaudhuli_end_jd = self.sunset_jd + (0.5 * night_ghati_length)
            
            # Calculate duration in hours
            duration_hours = (gaudhuli_end_jd - gaudhuli_start_jd) * 24
            
            logger.debug(f"Gaudhuli Muhurat: duration={duration_hours:.2f} hours, Start: {gaudhuli_start_jd:.6f}, End: {gaudhuli_end_jd:.6f}")
            
            return {
                'is_available': True,
                'gaudhuli_start_jd': gaudhuli_start_jd,
                'gaudhuli_end_jd': gaudhuli_end_jd,
                'duration_hours': duration_hours
            }
            
        except Exception as e:
            logger.error(f"Error calculating Gaudhuli Muhurat: {str(e)}")
            return {
                'is_available': False,
                'error': 'Could not calculate Gaudhuli Muhurat'
            }

    def get_abhijit_muhurat(self, sunrise_jd):
        """
        Calculate Abhijit Muhurat using ghati-based calculation.
        Abhijit is the 8th ghati of the day.
        
        Args:
            sunrise_jd: Julian date of sunrise
            
        Returns:
            tuple: (abhijit_start_jd, abhijit_end_jd) or (None, None) if calculation fails
        """
        try:
            # Use the pre-calculated ghati length from initialization
            ghati_length = self.ghati_length
            
            # Calculate Abhijit Muhurat using ghati-based timing
            # Start: sunrise + (7 * ghati_length)
            # End: sunrise + (8 * ghati_length)
            abhijit_start_jd = sunrise_jd + (7.0 * ghati_length)
            abhijit_end_jd = sunrise_jd + (8.0 * ghati_length)
            
            logger.info(f"Abhijit Muhurat: Ghati length {ghati_length*24:.2f}h, Duration: {ghati_length*24:.2f}h")
            logger.info(f"Abhijit Muhurat: sunrise_jd={sunrise_jd:.6f}, sunset_jd={self.sunset_jd:.6f}")
            logger.info(f"Abhijit Muhurat: abhijit_start_jd={abhijit_start_jd:.6f}, abhijit_end_jd={abhijit_end_jd:.6f}")
            
            return abhijit_start_jd, abhijit_end_jd
            
        except Exception as e:
            logger.error(f"Error calculating Abhijit Muhurat: {str(e)}")
            return None, None

    def is_abhijit_muhurat(self, jd, sunrise_jd):
        """
        Check if a given Julian date falls within Abhijit Muhurat.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            
        Returns:
            bool: True if jd is within Abhijit Muhurat, False otherwise
        """
        abhijit_start, abhijit_end = self.get_abhijit_muhurat(sunrise_jd)
        
        if abhijit_start is None or abhijit_end is None:
            return False
            
        return abhijit_start <= jd <= abhijit_end

    def get_vijaya_muhurat(self, sunrise_jd):
        """
        Calculate Vijaya Muhurat 
        Vijaya Muhurat spans from the 11th muhurat of the day.
        start_time = sunrise + 10 * ghati_length
        end_time = sunrise + 11 * ghati_length
        
        Args:
            sunrise_jd: Julian date of sunrise
            
        Returns:
            tuple: (vijaya_start_jd, vijaya_end_jd) or (None, None) if calculation fails
        """
        try:
            
            # Calculate Vijaya Muhurat: 10th to 11th ghati
            vijaya_start_jd = sunrise_jd + 10 * self.ghati_length
            vijaya_end_jd = sunrise_jd + 11 * self.ghati_length
            
            return vijaya_start_jd, vijaya_end_jd
            
        except Exception as e:
            logger.error(f"Error calculating Vijaya Muhurat: {str(e)}")
            return None, None

    def is_vijaya_muhurat(self, jd, sunrise_jd):
        """
        Check if a given Julian date falls within Vijaya Muhurat.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            
        Returns:
            bool: True if jd is within Vijaya Muhurat, False otherwise
        """
        vijaya_start, vijaya_end = self.get_vijaya_muhurat(sunrise_jd)
        
        if vijaya_start is None or vijaya_end is None:
            return False
            
        return vijaya_start <= jd <= vijaya_end

    def get_chaughadi_table(self, julian_date, latitude, longitude, sunrise_jd=None, sunset_jd=None, next_sunrise_jd=None, prev_sunset_jd=None):
        """
        Get the complete chaughadi table for a given date and weekday.
        
        Args:
            julian_date: Julian date for the day
            latitude: Latitude of the location
            longitude: Longitude of the location
            sunrise_jd: Pre-calculated sunrise Julian date (uses instance value if not provided)
            sunset_jd: Pre-calculated sunset Julian date (uses instance value if not provided)
            next_sunrise_jd: Pre-calculated next day sunrise Julian date (uses instance value if not provided)
            prev_sunset_jd: Pre-calculated previous day sunset Julian date (uses instance value if not provided)
            
        Returns:
            dict: Dictionary containing day and night chaughadi periods with times
        """
        try:
            # Use passed parameters if provided, otherwise use instance variables, otherwise calculate
            if sunrise_jd is None:
                sunrise_jd = self.sunrise_jd if hasattr(self, 'sunrise_jd') and self.sunrise_jd and julian_date == self.julian_date else get_sunrise(julian_date, latitude, longitude)
            if sunset_jd is None:
                sunset_jd = self.sunset_jd if hasattr(self, 'sunset_jd') and self.sunset_jd and julian_date == self.julian_date else get_sunset(julian_date, latitude, longitude)
            if next_sunrise_jd is None:
                next_sunrise_jd = self.next_sunrise_jd if hasattr(self, 'next_sunrise_jd') and self.next_sunrise_jd and julian_date == self.julian_date else get_sunrise(julian_date + 1, latitude, longitude)
            
            if not sunset_jd or not next_sunrise_jd:
                logger.error("Chaughadi Table: Could not calculate sunset/sunrise")
                return {'error': 'Could not calculate sunset/sunrise'}
            
            # Calculate day and night durations
            day_duration = sunset_jd - sunrise_jd
            night_duration = next_sunrise_jd - sunset_jd
            
            # Calculate chaughadi durations (8 periods each for day and night)
            day_chaughadi_duration = day_duration / 8.0
            night_chaughadi_duration = night_duration / 8.0
            
            # Traditional chaughadi sequences. Lords: Udveg=Sun, Char=Venus,
            # Labh=Mercury, Amrit=Moon, Kaal=Saturn, Shubh=Jupiter, Rog=Mars.
            # Day: starts at the weekday lord and steps +1 through the hora
            # order Udveg, Char, Labh, Amrit, Kaal, Shubh, Rog. Night: starts
            # at that day's 6th slot and steps +5 (Shubh, Amrit, Char, Rog,
            # Kaal, Labh, Udveg). Slot 8 repeats slot 1 in both.
            # Tests/test_chaughadi_sequence.py pins all 14 rows.
            day_choghadiya = {
                "Sunday": ["Udveg", "Char", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg"],
                "Monday": ["Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Char", "Labh", "Amrit"],
                "Tuesday": ["Rog", "Udveg", "Char", "Labh", "Amrit", "Kaal", "Shubh", "Rog"],
                "Wednesday": ["Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Char", "Labh"],
                "Thursday": ["Shubh", "Rog", "Udveg", "Char", "Labh", "Amrit", "Kaal", "Shubh"],
                "Friday": ["Char", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Char"],
                "Saturday": ["Kaal", "Shubh", "Rog", "Udveg", "Char", "Labh", "Amrit", "Kaal"]
            }
            
            night_choghadiya = {
                "Sunday": ["Shubh", "Amrit", "Char", "Rog", "Kaal", "Labh", "Udveg", "Shubh"],
                "Monday": ["Char", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Char"],
                "Tuesday": ["Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Char", "Rog", "Kaal"],
                "Wednesday": ["Udveg", "Shubh", "Amrit", "Char", "Rog", "Kaal", "Labh", "Udveg"],
                "Thursday": ["Amrit", "Char", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit"],
                "Friday": ["Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Char", "Rog"],
                "Saturday": ["Labh", "Udveg", "Shubh", "Amrit", "Char", "Rog", "Kaal", "Labh"]
            }
            
            # Use instance vaara
            vaara = self.vaara
            # Get chaughadi sequences for this weekday
            day_sequence = day_choghadiya.get(vaara)
            night_sequence = night_choghadiya.get(vaara)
            
            # Calculate combined chaughadi periods (day + night)
            combined_periods = []
            
            # Add day periods
            for i, chaughadi_type in enumerate(day_sequence):
                period_start = sunrise_jd + (i * day_chaughadi_duration)
                period_end = period_start + day_chaughadi_duration
                combined_periods.append({
                    'period': i + 1,
                    'type': chaughadi_type,
                    'start_jd': period_start,
                    'end_jd': period_end,
                    'duration_hours': day_chaughadi_duration * 24,
                    'time_of_day': 'day'
                })
            
            # Add night periods
            for i, chaughadi_type in enumerate(night_sequence):
                period_start = sunset_jd + (i * night_chaughadi_duration)
                period_end = period_start + night_chaughadi_duration
                combined_periods.append({
                    'period': i + 9,  # Continue numbering from day periods
                    'type': chaughadi_type,
                    'start_jd': period_start,
                    'end_jd': period_end,
                    'duration_hours': night_chaughadi_duration * 24,
                    'time_of_day': 'night'
                })
            
            logger.debug(f"Chaughadi Table: {vaara}, Total: {len(combined_periods)} periods")
            
            return combined_periods
            
        except Exception as e:
            logger.error(f"Error calculating chaughadi table: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_chaughadi_type(self, jd, latitude, longitude):
        """
        Get the chaughadi type for a given Julian date.
        
        Args:
            jd: Julian date to check
            latitude: Latitude of the location
            longitude: Longitude of the location
            
        Returns:
            str: Chaughadi type ('Udveg', 'Char', 'Labh', 'Amrit', 'Kaal', 'Shubh', 'Rog') or None
        """
        try:
            # Use instance variables for sunrise/sunset
            chaughadi_table = self.get_chaughadi_table(jd, latitude, longitude,
                                                         sunrise_jd=self.sunrise_jd if hasattr(self, 'sunrise_jd') else None,
                                                         sunset_jd=self.sunset_jd if hasattr(self, 'sunset_jd') else None,
                                                         next_sunrise_jd=self.next_sunrise_jd if hasattr(self, 'next_sunrise_jd') else None,
                                                         prev_sunset_jd=self.prev_sunset_jd if hasattr(self, 'prev_sunset_jd') else None)
            
            if isinstance(chaughadi_table, list):
                # Check all periods in the combined table
                for period in chaughadi_table:
                    if period['start_jd'] <= jd <= period['end_jd']:
                        return period['type']
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting chaughadi type: {str(e)}")
            return None

    def get_chaughadi_table_for_date(self, jd):
        """
        Get the complete chaughadi table for a given Julian date.
        Uses Vaar class to determine the weekday automatically.
        
        Args:
            jd: Julian date
            
        Returns:
            list: List of chaughadi periods with times
        """
        try:
            latitude, longitude = self.latitude, self.longitude
            
            # Get the chaughadi table directly - use instance variables for sunrise/sunset
            return self.get_chaughadi_table(jd, latitude, longitude,
                                             sunrise_jd=self.sunrise_jd if hasattr(self, 'sunrise_jd') else None,
                                             sunset_jd=self.sunset_jd if hasattr(self, 'sunset_jd') else None,
                                             next_sunrise_jd=self.next_sunrise_jd if hasattr(self, 'next_sunrise_jd') else None,
                                             prev_sunset_jd=self.prev_sunset_jd if hasattr(self, 'prev_sunset_jd') else None)
            
        except Exception as e:
            logger.error(f"Error getting chaughadi table for date: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_chaughadi_type_for_date(self, jd):
        """
        Get the chaughadi type for a given Julian date.
        Uses Vaar class to determine the weekday automatically.

        Args:
            jd: Julian date to check
            
        Returns:
            str: Chaughadi type ('Udveg', 'Char', 'Labh', 'Amrit', 'Kaal', 'Shubh', 'Rog') or None
        """
        try:
            if not self.place:
                logger.error("Chaughadi Type: Place object not available")
                return None
                
            latitude, longitude = self.place.ret_lat_long()
            
            # Get the chaughadi type directly
            return self.get_chaughadi_type(jd, latitude, longitude)
            
        except Exception as e:
            logger.error(f"Error getting chaughadi type for date: {str(e)}")
            return None

    def get_all_muhurats(self):
        """
        Get all muhurat information with time slots and labels for the initialized date.
        
        Returns:
            dict: Dictionary containing all muhurat information with time slots
        """
        try:
            if hasattr(self, 'muhurat_data') and self.muhurat_data:
                return self.muhurat_data
            else:
                logger.error("Muhurat data not available")
                return {'error': 'Muhurat data not available'}
                
        except Exception as e:
            logger.error(f"Error getting all muhurats: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_muhurat_by_type(self, muhurat_type):
        """
        Get specific muhurat type information for the initialized date.

        Args:
            muhurat_type: Type of muhurat ('brahma_muhurat', 'abhijit_muhurat', etc.)

        Returns:
            dict: Dictionary containing specific muhurat information
        """
        try:
            # Get all muhurats for the date
            all_muhurats = self.get_all_muhurats()
            
            if 'error' in all_muhurats:
                return all_muhurats
            
            # Return specific muhurat type
            if muhurat_type in all_muhurats.get('muhurat_types', {}):
                return all_muhurats['muhurat_types'][muhurat_type]
            else:
                return {'error': f'Muhurat type {muhurat_type} not found'}
                
        except Exception as e:
            logger.error(f"Error getting muhurat by type: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_time_slots_for_date(self):
        """
        Get all time slots for the initialized date, sorted by time.
        
        Returns:
            list: List of time slots sorted by start time
        """
        try:
            # Get all muhurats for the date
            all_muhurats = self.get_all_muhurats()
            
            if 'error' in all_muhurats:
                return []
            
            return all_muhurats.get('time_slots', [])
            
        except Exception as e:
            logger.error(f"Error getting time slots: {str(e)}")
            return []

    def _calculate_day_divisions(self, sunrise_jd, sunset_jd=None):
        """
        Calculate day duration and 8-part divisions (optimized shared method).
        
        Args:
            sunrise_jd: Julian date of sunrise
            sunset_jd: Optional pre-calculated sunset Julian date (uses self.sunset_jd if available)
            
        Returns:
            tuple: (sunset_jd, day_duration, part_duration) or (None, None, None) if calculation fails
        """
        try:
            # Use provided sunset_jd, then instance variable, then calculate
            if sunset_jd is None:
                sunset_jd = self.sunset_jd if hasattr(self, 'sunset_jd') and self.sunset_jd else None
            
            # If still None, calculate it
            if sunset_jd is None:
                latitude, longitude = self.latitude, self.longitude
                sunset_jd = get_sunset(sunrise_jd, latitude, longitude)
            
            if not sunset_jd:
                logger.error("Day divisions: Could not calculate sunset")
                return None, None, None
            
            # Calculate day duration and part duration
            day_duration = sunset_jd - sunrise_jd
            part_duration = day_duration / 8.0
            
            return sunset_jd, day_duration, part_duration
            
        except Exception as e:
            logger.error(f"Error calculating day divisions: {str(e)}")
            return None, None, None

    def get_rahu_kaal(self, sunrise_jd, vaara):
        """
        Calculate Rahu Kaal (inauspicious period ruled by Rahu).
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            dict: Dictionary with 'start_jd', 'end_jd', 'duration_hours', 'description' keys, or None if calculation fails
        """
        try:
            # Use optimized shared calculation
            sunset_jd, day_duration, part_duration = self._calculate_day_divisions(sunrise_jd)
            if sunset_jd is None:
                return None
            
            # Rahu Kaal allocation for each weekday
            rahu_kaal_parts = {
                "Monday": 2,    # 2nd part
                "Tuesday": 7,   # 7th part
                "Wednesday": 5, # 5th part
                "Thursday": 6,  # 6th part
                "Friday": 4,    # 4th part
                "Saturday": 3,  # 3rd part
                "Sunday": 8     # 8th part
            }
            
            rahu_part = rahu_kaal_parts.get(vaara)  
            
            # Calculate Rahu Kaal start and end times
            rahu_start_jd = sunrise_jd + ((rahu_part - 1) * part_duration)
            rahu_end_jd = rahu_start_jd + part_duration
            
            logger.debug(f"Rahu Kaal: {vaara}, Part {rahu_part}, Duration: {part_duration*24:.2f}h")
            
            return {
                'start_jd': rahu_start_jd,
                'end_jd': rahu_end_jd,
                'duration_hours': part_duration * 24,
                'description': 'Inauspicious for new ventures'
            }
            
        except Exception as e:
            logger.error(f"Error calculating Rahu Kaal: {str(e)}")
            return None

    def is_rahu_kaal(self, jd, sunrise_jd, vaara):
        """
        Check if a given Julian date falls within Rahu Kaal.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            bool: True if jd is within Rahu Kaal, False otherwise
        """
        rahu_info = self.get_rahu_kaal(sunrise_jd, vaara)
        
        if not rahu_info or 'start_jd' not in rahu_info or 'end_jd' not in rahu_info:
            return False
            
        return rahu_info['start_jd'] <= jd <= rahu_info['end_jd']

    def get_gulika_kaal(self, sunrise_jd, vaara):
        """
        Calculate Gulika Kaal (a.k.a. Mandi Kaal) - inauspicious period ruled by Gulika.
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            dict: Dictionary with 'start_jd', 'end_jd', 'duration_hours', 'description' keys, or None if calculation fails
        """
        try:
            # Use optimized shared calculation
            sunset_jd, day_duration, part_duration = self._calculate_day_divisions(sunrise_jd)
            if sunset_jd is None:
                return None
            
            # Gulika Kaal allocation for each weekday
            gulika_kaal_parts = {
                "Monday": 6,    # 6th part
                "Tuesday": 5,   # 5th part
                "Wednesday": 4, # 4th part
                "Thursday": 3,  # 3rd part
                "Friday": 2,    # 2nd part
                "Saturday": 1,  # 1st part
                "Sunday": 7     # 7th part
            }
            
            gulika_part = gulika_kaal_parts.get(vaara, 1)  # Default to Monday's part
            
            # Calculate Gulika Kaal start and end times
            gulika_start_jd = sunrise_jd + ((gulika_part - 1) * part_duration)
            gulika_end_jd = gulika_start_jd + part_duration
            
            logger.debug(f"Gulika Kaal: {vaara}, Part {gulika_part}, Duration: {part_duration*24:.2f}h")
            
            return {
                'start_jd': gulika_start_jd,
                'end_jd': gulika_end_jd,
                'duration_hours': part_duration * 24,
                'description': 'Inauspicious for new work, good for spiritual practices'
            }
            
        except Exception as e:
            logger.error(f"Error calculating Gulika Kaal: {str(e)}")
            return None

    def is_gulika_kaal(self, jd, sunrise_jd, vaara):
        """
        Check if a given Julian date falls within Gulika Kaal.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            bool: True if jd is within Gulika Kaal, False otherwise
        """
        gulika_info = self.get_gulika_kaal(sunrise_jd, vaara)
        
        if not gulika_info or 'start_jd' not in gulika_info or 'end_jd' not in gulika_info:
            return False
            
        return gulika_info['start_jd'] <= jd <= gulika_info['end_jd']

    def get_yamaganda_kaal(self, sunrise_jd, vaara):
        """
        Calculate Yamaganda Kaal (very inauspicious period ruled by Yama).
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            dict: Dictionary with 'start_jd', 'end_jd', 'duration_hours', 'description' keys, or None if calculation fails
        """
        try:
            # Use optimized shared calculation
            sunset_jd, day_duration, part_duration = self._calculate_day_divisions(sunrise_jd)
            if sunset_jd is None:
                return None
            
            # Yamaganda Kaal allocation for each weekday
            yamaganda_kaal_parts = {
                "Monday": 4,    # 4th part
                "Tuesday": 3,   # 3rd part
                "Wednesday": 2, # 2nd part
                "Thursday": 1,  # 1st part
                "Friday": 7,    # 7th part
                "Saturday": 6,  # 6th part
                "Sunday": 5     # 5th part
            }
            
            yamaganda_part = yamaganda_kaal_parts.get(vaara, 5)  # Default to Monday's part
            
            # Calculate Yamaganda Kaal start and end times
            yamaganda_start_jd = sunrise_jd + ((yamaganda_part - 1) * part_duration)
            yamaganda_end_jd = yamaganda_start_jd + part_duration
            
            logger.debug(f"Yamaganda Kaal: {vaara}, Part {yamaganda_part}, Duration: {part_duration*24:.2f}h")
            
            return {
                'start_jd': yamaganda_start_jd,
                'end_jd': yamaganda_end_jd,
                'duration_hours': part_duration * 24,
                'description': 'Very inauspicious period'
            }
            
        except Exception as e:
            logger.error(f"Error calculating Yamaganda Kaal: {str(e)}")
            return None

    def is_yamaganda_kaal(self, jd, sunrise_jd, vaara):
        """
        Check if a given Julian date falls within Yamaganda Kaal.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            bool: True if jd is within Yamaganda Kaal, False otherwise
        """
        yamaganda_info = self.get_yamaganda_kaal(sunrise_jd, vaara)
        
        if not yamaganda_info or 'start_jd' not in yamaganda_info or 'end_jd' not in yamaganda_info:
            return False
            
        return yamaganda_info['start_jd'] <= jd <= yamaganda_info['end_jd']

    def get_dur_muhurat(self, sunrise_jd, vaara):
        """
        Calculate Dur Muhurat (inauspicious period).
        Returns list of periods since some weekdays have multiple Dur Muhurats.
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            list: List of dictionaries containing Dur Muhurat period information
        """
        try:
            # Use the pre-calculated ghati length from initialization
            ghati_length = self.ghati_length
            
            # Dur Muhurat ghati allocation for each weekday
            dur_muhurat_ghatis = {
                "Sunday": [14],
                "Monday": [9, 12],
                "Tuesday": [4, 7],
                "Wednesday": [8],
                "Thursday": [6, 12],
                "Friday": [4, 9],
                "Saturday": [1, 2]
            }
            
            dur_ghatis = dur_muhurat_ghatis.get(vaara, [])
            dur_periods = []
            
            # Calculate Dur Muhurat periods for each ghati
            for ghati in dur_ghatis:
                # Calculate start and end times for this ghati
                # start_jd = sunrise_jd + (ghati - 1) * ghati_length
                # end_jd = sunrise_jd + ghati * ghati_length
                start_jd = sunrise_jd + ((ghati - 1) * ghati_length)
                end_jd = sunrise_jd + (ghati * ghati_length)
                
                dur_period = {
                    'start_jd': start_jd,
                    'end_jd': end_jd,
                    'duration_hours': ghati_length * 24,
                    'description': 'Inauspicious period'
                }
                dur_periods.append(dur_period)
            
            logger.debug(f"Dur Muhurat: {vaara}, Ghatis {dur_ghatis}, Duration: {ghati_length*24:.2f}h each")
            
            return dur_periods
            
        except Exception as e:
            logger.error(f"Error calculating Dur Muhurat: {str(e)}")
            return []

    def is_dur_muhurat(self, jd, sunrise_jd, vaara):
        """
        Check if a given Julian date falls within Dur Muhurat.
        
        Args:
            jd: Julian date to check
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            bool: True if jd is within Dur Muhurat, False otherwise
        """
        dur_periods = self.get_dur_muhurat(sunrise_jd, vaara)
        
        if not dur_periods:
            return False
            
        # Check if jd falls within any Dur Muhurat period
        for period in dur_periods:
            if period['start_jd'] <= jd <= period['end_jd']:
                return True
                
        return False

    def get_inauspicious_periods(self, sunrise_jd, vaara):
        """
        Get all inauspicious periods (Rahu Kaal, Gulika Kaal, Yamaganda Kaal, Dur Muhurat) for a given sunrise and weekday.
        Now uses individual methods for each kaal type.
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            dict: Dictionary containing all inauspicious period information
        """
        try:
            result = {
                'sunrise_jd': sunrise_jd,
                'vaara': vaara,
                'rahu_kaal': {},
                'gulika_kaal': {},
                'yamaganda_kaal': {},
                'dur_muhurat': []
            }
            
            # Call individual methods for each kaal type
            rahu_info = self.get_rahu_kaal(sunrise_jd, vaara)
            if rahu_info and 'start_jd' in rahu_info:
                result['rahu_kaal'] = rahu_info
            
            gulika_info = self.get_gulika_kaal(sunrise_jd, vaara)
            if gulika_info and 'start_jd' in gulika_info:
                result['gulika_kaal'] = gulika_info
            
            yamaganda_info = self.get_yamaganda_kaal(sunrise_jd, vaara)
            if yamaganda_info and 'start_jd' in yamaganda_info:
                result['yamaganda_kaal'] = yamaganda_info
            
            # Calculate Dur Muhurat periods
            dur_muhurat_periods = self.get_dur_muhurat(sunrise_jd, vaara)
            if dur_muhurat_periods:
                result['dur_muhurat'] = dur_muhurat_periods
            
            logger.debug(f"Inauspicious periods for {vaara}: calculated successfully")
            
            return result
            
        except Exception as e:
            logger.error(f"Error getting inauspicious periods: {str(e)}")
            return {'error': 'Could not calculate muhurats'}

    def get_complete_muhurat_info(self, sunrise_jd, vaara):
        """
        Get complete muhurat information including both auspicious and inauspicious periods.
        
        Args:
            sunrise_jd: Julian date of sunrise
            vaara: Weekday
            
        Returns:
            dict: Dictionary containing all muhurat and kaal information
        """
        try:
            # Get auspicious muhurats (now includes chaughadi table)
            auspicious = self.get_all_muhurats(sunrise_jd, vaara)
            
            # Get inauspicious periods
            inauspicious = self.get_inauspicious_periods(sunrise_jd, vaara)
            
            # Combine both
            complete_info = {
                'sunrise_jd': sunrise_jd,
                'vaara': vaara,
                'auspicious_periods': auspicious,
                'inauspicious_periods': inauspicious
            }
            
            return complete_info
            
        except Exception as e:
            logger.error(f"Error getting complete muhurat info: {str(e)}")
            return {'error': 'Could not calculate muhurats'}