"""
Class for Panchang component Yoga
 - Calculate Yoga: sun and moon position
 - Determine suitability
"""

# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

class Yoga:
    yogas = [
        "Vishkambha",
        "Priti",
        "Ayushman",
        "Saubhagya",
        "Shobhana",
        "Atiganda",
        "Sukarma",
        "Dhriti",
        "Shoola",
        "Ganda",
        "Vriddhi",
        "Dhruva",
        "Vyaghata",
        "Harshana",
        "Vajra",
        "Siddhi",
        "Vyatipata",
        "Variyan",
        "Parigha",
        "Shiva",
        "Siddha",
        "Sadhya",
        "Shubha",
        "Shukla",
        "Brahma",
        "Indra",
        "Vaidhriti"
    ]

    def __init__(self, moon_position, sun_position):
    # Initialize Yoga

        # Sum of Sun's and Moon's positions (in degrees)
        sum_deg = sun_position + moon_position

        # Divide by 13° 20' (13 + 20/60 = 13.3333 degrees)
        yoga_index = int(sum_deg / 13.3333)

        # Ensure the yoga index is within the range of 0 to 26 (for 27 yogas)
        yoga_index = yoga_index % 27

        # Return the yoga name from the list
        self.yoga = Yoga.yogas[yoga_index]

    def get_yoga(self):
        # return yoga
        return self.yoga
