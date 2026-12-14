"""
Class for Panchang component Tithi
 - Calculate lunar phase - Krishna,Shukla
 - Calculate tithi based on moon, sun positions
 - Determine suitability
"""
# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

class Tithi:
    # List of Tithi names, marriage, house-warming, new projects, birth ceremony, signing a contract, harsh proceedings
    tithi_names = [
        "Purnima",
        "Pratipada",
        "Dwitiya",
        "Tritiya",
        "Chaturthi",
        "Panchami",
        "Shashthi",
        "Saptami",
        "Ashtami",
        "Navami",
        "Dashami",
        "Ekadashi",
        "Dwadashi",
        "Trayodashi",
        "Chaturdashi",
        "Amavasya"
    ]

    def __init__(self, moon_position,sun_position):
        # Calculate Tithi (Lunar day)
        tithi = ((moon_position - sun_position)%360) /12
        self.tithi_fraction = tithi - int(tithi)

        self.tithi_number = int(tithi) + 1

        if self.tithi_number > 30:  # If Tithi exceeds 30, it should wrap around
            self.tithi_number = 1

        self.paksha = ""

        if 1 <= self.tithi_number <= 14:
            self.paksha = "Shukla"
            tn = Tithi.tithi_names[self.tithi_number]
        elif self.tithi_number == 15:
            self.paksha = "Shukla"
            tn = Tithi.tithi_names[0]
        else:
            self.paksha = "Krishna"
            tn = Tithi.tithi_names[self.tithi_number - 15]

        self.tithi_name = tn

    def get_tithi_text(self):
        # return Tithi details
        return self.tithi_name

    def get_tithi(self):
        # return Tithi details
        return self.tithi_number, self.tithi_fraction

    def get_tithi_num(self):
        # return Tithi number
        return self.tithi_number

    def get_paksha(self):
        #return paksha
        return self.paksha


def kundali_paksha(kundali):
    """'Shukla' or 'Krishna' at the moment ``kundali`` is cast, from its Moon's
    and Sun's sidereal longitudes (Tithi)."""
    data = kundali.planet_data
    return Tithi(data["Moon"]["abs degree"], data["Sun"]["abs degree"]).get_paksha()
