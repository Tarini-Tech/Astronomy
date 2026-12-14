"""
Class for Panchang component Hora
 - Calculate Hora based on sunrise/sunset and day of week
 - Divide day into 12 parts (sunrise to sunset) and night into 12 parts (sunset to sunrise)
 - Assign planets based on day of week and hora sequence
"""
import datetime
from muhurat_core.generic.location import revjul
from .ephemeris import get_sunrise, get_sunset
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

class Hora:
    
    # Day of week to ruling planet mapping
    DAY_TO_PLANET = {
        "Monday": "Moon",
        "Tuesday": "Mars", 
        "Wednesday": "Mercury",
        "Thursday": "Jupiter",
        "Friday": "Venus",
        "Saturday": "Saturn",
        "Sunday": "Sun"
    }
    
    # Hora sequence: Saturn → Jupiter → Mars → Sun → Venus → Mercury → Moon
    HORA_SEQUENCE = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"]
    
    def __init__(self, jdate, latitude, longitude):
        """
        Initialize Hora calculation
        
        Args:
            jdate: Julian date
            latitude: Geographic latitude
            longitude: Geographic longitude
        """
        self.jdate = jdate
        self.latitude = latitude
        self.longitude = longitude
        
        # Get sunrise and sunset for the day
        self.sunrise_jd = get_sunrise(jdate, latitude, longitude)
        self.sunset_jd = get_sunset(jdate, latitude, longitude)
        
        # Handle case where sunset is on the next day
        if self.sunset_jd < self.sunrise_jd:
            self.sunset_jd += 1.0
        
        # Calculate day and night durations
        self.day_duration = self.sunset_jd - self.sunrise_jd
        self.night_duration = 24.0 - self.day_duration  # Assuming 24-hour day
        
        # Calculate duration of each hora (in Julian days)
        self.day_hora_duration = self.day_duration / 12.0
        self.night_hora_duration = self.night_duration / 12.0
        
        # Get the day of week
        year, month, day, hour = revjul(jdate)
        weekday_index = datetime.date(year, month, day).weekday()
        
        # Adjust for sunrise-based day calculation
        if self.sunrise_jd > jdate:
            if weekday_index > 0:
                weekday_index = weekday_index - 1
            else:
                weekday_index = 6
        
        self.day_of_week = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][weekday_index]
        self.ruling_planet = self.DAY_TO_PLANET[self.day_of_week]
        
        logger.info(f"Hora initialized for {self.day_of_week} with ruling planet {self.ruling_planet}")
    
    def get_hora_for_time(self, target_jdate):
        """
        Get the hora (ruling planet) for a specific time
        
        Args:
            target_jdate: Julian date for which to calculate hora
            
        Returns:
            tuple: (hora_planet, hora_number, is_day_hora)
        """
        if target_jdate < self.sunrise_jd:
            # Before sunrise - use previous day's night horas
            return self._get_night_hora(target_jdate, previous_day=True)
        elif self.sunrise_jd <= target_jdate < self.sunset_jd:
            # During day - use day horas
            return self._get_day_hora(target_jdate)
        else:
            # After sunset - use night horas
            return self._get_night_hora(target_jdate, previous_day=False)
    
    def _get_day_hora(self, target_jdate):
        """
        Calculate day hora (sunrise to sunset)
        
        Args:
            target_jdate: Julian date within day time
            
        Returns:
            tuple: (hora_planet, hora_number, is_day_hora=True)
        """
        # Calculate which hora slot (0-11)
        time_from_sunrise = target_jdate - self.sunrise_jd
        hora_number = int(time_from_sunrise / self.day_hora_duration)
        
        # Ensure hora_number is within 0-11 range
        hora_number = min(hora_number, 11)
        hora_number = max(hora_number, 0)  # Ensure non-negative
        
        # Get the planet for this hora
        hora_planet = self._get_hora_planet(hora_number)
        
        return hora_planet, hora_number + 1, True
    
    def _get_night_hora(self, target_jdate, previous_day=False):
        """
        Calculate night hora (sunset to sunrise)
        
        Args:
            target_jdate: Julian date within night time
            previous_day: Whether to use previous day's ruling planet
            
        Returns:
            tuple: (hora_planet, hora_number, is_day_hora=False)
        """
        if previous_day:
            # Use previous day's sunset as reference
            prev_sunset = self.sunset_jd - 1.0  # Previous day's sunset
            time_from_sunset = target_jdate - prev_sunset
            ruling_planet = self._get_previous_day_ruling_planet()
        else:
            # Use current day's sunset as reference
            time_from_sunset = target_jdate - self.sunset_jd
            ruling_planet = self.ruling_planet
        
        # Calculate which hora slot (0-11)
        hora_number = int(time_from_sunset / self.night_hora_duration)
        
        # Ensure hora_number is within 0-11 range
        hora_number = min(hora_number, 11)
        hora_number = max(hora_number, 0)  # Ensure non-negative
        
        # Get the planet for this hora
        hora_planet = self._get_hora_planet(hora_number, ruling_planet)
        
        return hora_planet, hora_number + 1, False
    
    def _get_hora_planet(self, hora_index, ruling_planet=None):
        """
        Get the planet for a specific hora index
        
        Args:
            hora_index: Index of hora (0-11)
            ruling_planet: Ruling planet for the day (defaults to self.ruling_planet)
            
        Returns:
            str: Planet name for the hora
        """
        if ruling_planet is None:
            ruling_planet = self.ruling_planet
        
        # Find the index of the ruling planet in the hora sequence
        ruling_index = self.HORA_SEQUENCE.index(ruling_planet)
        
        # Calculate the planet for this hora
        planet_index = (ruling_index + hora_index) % 7
        
        return self.HORA_SEQUENCE[planet_index]
    
    def _get_previous_day_ruling_planet(self):
        """
        Get the ruling planet for the previous day
        
        Returns:
            str: Previous day's ruling planet
        """
        prev_day_index = (list(self.DAY_TO_PLANET.keys()).index(self.day_of_week) - 1) % 7
        prev_day = list(self.DAY_TO_PLANET.keys())[prev_day_index]
        return self.DAY_TO_PLANET[prev_day]
    
    def get_all_day_horas(self):
        """
        Get all day horas with their time ranges
        
        Returns:
            list: List of tuples (hora_number, planet, start_time_jd, end_time_jd)
        """
        horas = []
        for i in range(12):
            start_time = self.sunrise_jd + (i * self.day_hora_duration)
            end_time = self.sunrise_jd + ((i + 1) * self.day_hora_duration)
            planet = self._get_hora_planet(i)
            horas.append((i + 1, planet, start_time, end_time))
        
        return horas
    
    def get_all_night_horas(self):
        """
        Get all night horas with their time ranges
        
        Returns:
            list: List of tuples (hora_number, planet, start_time_jd, end_time_jd)
        """
        horas = []
        for i in range(12):
            start_time = self.sunset_jd + (i * self.night_hora_duration)
            end_time = self.sunset_jd + ((i + 1) * self.night_hora_duration)
            planet = self._get_hora_planet(i)
            horas.append((i + 1, planet, start_time, end_time))
        
        return horas
    
    def get_hora_info(self, target_jdate):
        """
        Get comprehensive hora information for a specific time
        
        Args:
            target_jdate: Julian date for which to get hora info
            
        Returns:
            dict: Dictionary containing hora information
        """
        hora_planet, hora_number, is_day = self.get_hora_for_time(target_jdate)
        
        # Convert Julian dates to readable time format
        def jd_to_time(jd):
            year, month, day, hour = revjul(jd)
            return f"{int(hour):02d}:{int((hour % 1) * 60):02d}"
        
        info = {
            "day_of_week": self.day_of_week,
            "ruling_planet": self.ruling_planet,
            "hora_planet": hora_planet,
            "hora_number": hora_number,
            "is_day_hora": is_day,
            "sunrise_time": jd_to_time(self.sunrise_jd),
            "sunset_time": jd_to_time(self.sunset_jd),
            "target_time": jd_to_time(target_jdate)
        }
        
        return info
