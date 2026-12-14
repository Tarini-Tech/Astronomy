"""A place: latitude, longitude and the timezone found from them."""
from timezonefinder import TimezoneFinder


_TF = None


def _timezone_finder():
    """One shared TimezoneFinder for the process.

    Constructing TimezoneFinder loads its timezone-boundary dataset, which
    measured at ~880ms on Cloud Run. Place() was building a fresh one on every
    instantiation, and a single fresh /location request builds four Place
    objects — roughly 3.5s of a 3.6s request spent loading the same data four
    times over. The instance is stateless for lookups, so it is reused.
    """
    global _TF
    if _TF is None:
        _TF = TimezoneFinder()
    return _TF


class Place:
    def __init__(self, city=None, state=None, country=None, latitude=None, longitude=None):
        """
        Constructor for Place class.
        
        Args:
            city: City name (for geocoding)
            state: State name (for geocoding)
            country: Country name (for geocoding)
            latitude: Latitude coordinate (alternative to geocoding)
            longitude: Longitude coordinate (alternative to geocoding)
        """
        if latitude is not None and longitude is not None:
            # Use coordinates directly
            self.latitude = latitude
            self.longitude = longitude
            self.city = city or "Unknown"
            self.state = state or "Unknown"
            self.country = country or "Unknown"
        else:
            raise ValueError("Place needs latitude and longitude; the engine does not geocode")

        # Calculate timezone from coordinates
        self.timezone = _timezone_finder().timezone_at(
            lng=self.longitude,
            lat=self.latitude)  # Get timezone string based on lat/lon

    def ret_lat_long(self):
        return self.latitude,self.longitude

    def ret_timezone(self):
        return self.timezone

