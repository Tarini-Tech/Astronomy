"""
Class for Panchang component Karana
 - Calculate Karana based on moon tithi
 - Determine suitability for activity
"""

class Karana:
    # Define Karanas
    karanas_movable = ["Bava", "Balava", "Kaulava", "Taitila", "Garija", "Vanija", "Vishti"]
    karanas_fixed = ["Shakuni", "Chatushpada", "Naga", "Kimstughna"]

    def __init__(self, tithi_number, tithi_fraction):
        # initialise Karana based on the tithi and tithi_fraction

        tithi = tithi_number + tithi_fraction

        # if the tithi falls between Shukla Pratipada (2nd half) and Krishna Chaturdashi (1st half),
        # it is a movable karana
        if 1.5 <= tithi < 29.5:
            self.karana = Karana.karanas_movable[int((((tithi * 2) - 3) % 7))]
        # else, assign one of the four fixed karanas
        else:
            if 29.5 <= tithi < 30:
                self.karana = Karana.karanas_fixed[0]
            elif 30 <= tithi < 30.5:
                self.karana = Karana.karanas_fixed[1]
            elif tithi >= 30.5:
                self.karana = Karana.karanas_fixed[2]
            else:
                self.karana = Karana.karanas_fixed[3]

    def get_karana(self):
        # return karana name
        return self.karana
