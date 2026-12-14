"""
Class for Nakshatra
 - Calculate Nakshatra using planet position

Tara bala, which judges a nakshatra for a native, is private:
muhurat_core.interpretation.bala.
"""

class Nakshatra:

    # Nakshatra, ruler dictionary

    details = [
        ("Ashwini", "Ketu"), ("Bharani", "Venus"), ("Krittika", "Sun"), ("Rohini", "Moon"),
        ("Mrigashira", "Mars"), ("Ardra", "Rahu"), ("Punarvasu", "Jupiter"), ("Pushya", "Saturn"),
        ("Ashlesha", "Mercury"), ("Magha", "Ketu"), ("Purva Phalguni", "Venus"), ("Uttara Phalguni", "Sun"),
        ("Hasta", "Moon"), ("Chitra", "Mars"), ("Swati", "Rahu"), ("Vishakha", "Jupiter"),
        ("Anuradha", "Saturn"), ("Jyeshtha", "Mercury"), ("Mula", "Ketu"), ("Purva Ashadha", "Venus"),
        ("Uttara Ashadha", "Sun"), ("Shravana", "Moon"), ("Dhanishta", "Mars"), ("Shatabhisha", "Rahu"),
        ("Purva Bhadrapada", "Jupiter"), ("Uttara Bhadrapada", "Saturn"), ("Revati", "Mercury")
    ]

    # Primary dictionary: name -> (index, lord)
    nakshatra_data = {name: (idx, lord) for idx, (name, lord) in enumerate(details)}

    # Reverse lookup: index -> name (precomputed for speed)
    index_to_name = {idx: name for idx, (name, _) in enumerate(details)}

    def __init__(self, planet_degree):
        # Calculate Nakshatra for planet_degree
        self.nakshatra_index = int(planet_degree // (360/27))
        self.nakshatra = self.index_to_name.get(self.nakshatra_index, "Unknown")  # 0 to 26
        self.pada = int((planet_degree - (self.nakshatra_index * (360/27))) // (360/108)) + 1  # 0 to 3
        self.nakshatra_fraction = (planet_degree - (self.nakshatra_index * (360/27))) / (360/27)
        self.lord = self.details[self.nakshatra_index][1] if 0 <= self.nakshatra_index < 27 else "Unknown"
        self.degree = planet_degree
        self.nakshatra_index += 1


    def get_nakshatra(self):
        # return nakshatra name
        return self.nakshatra

    def get_nakshatra_num(self):
        # return nakshatra num
        return self.nakshatra_index

    def get_nakshatra_pada(self):
        # return nakshatra pada
        return self.pada

    def get_index (self, name):
        # return index number
        return self.nakshatra_data[name][0] if name in self.nakshatra_data else -1

    def get_nak_fraction (self):
        # return nakshatra fraction
        return self.nakshatra_fraction

    def difference(self,name):
        """
        Calculate position of nakshatra with respect to self
            Arg:
                name: current nakshatra
            Returns:
                distance
        """
        nak_index = self.get_index(name) + 1

        if self.nakshatra_index >= nak_index:
            distance = (self.nakshatra_index - nak_index + 1)
        else:
            distance = (28 - nak_index + self.nakshatra_index)

        return distance

if __name__ == "__main__":
    print("=== Testing Nakshatra Class ===")

    # Test cases: (degree, expected_nakshatra, expected_pada, expected_lord)
    test_cases = [
        (0.0, "Ashwini", 1, "Ketu"),  # Start of Ashwini
        (13.34, "Bharani", 1, "Venus"),  # Start of Bharani
        (26.67, "Krittika", 1, "Sun"),  # Start of Krittika
        (353.33, "Revati", 2, "Mercury"),  # Second pada of Revati
        (359.999, "Revati", 4, "Mercury"),  # Last pada of Revati
        (106, "Pushya", 4, "Mercury"),  # Pushya
        (-5.0, "Invalid", 4, "Invalid"),  # Negative degree (wraps around)
        (400.0, "Invalid", 2, "Invalid")  # Degree > 360
    ]

    for degree, exp_nak, exp_pada, exp_lord in test_cases:
        print(f"\nTesting degree: {degree}")
        nak = Nakshatra(degree)

        # Test nakshatra name
        print(f"Nakshatra: {nak.nakshatra} (Expected: {exp_nak}) {'✅' if nak.nakshatra == exp_nak else '❌'}")

        # Test pada
        print(f"Pada: {nak.pada} (Expected: {exp_pada}) {'✅' if nak.pada == exp_pada else '❌'}")

        # Test lord
        print(f"Lord: {nak.lord} (Expected: {exp_lord}) {'✅' if nak.lord == exp_lord else '❌'}")

        # Test index
        expected_index = Nakshatra.nakshatra_data[exp_nak][0] + 1 if exp_nak in Nakshatra.nakshatra_data else -1
        print(
            f"Index: {nak.nakshatra_index} (Expected: {expected_index}) {'✅' if nak.nakshatra_index == expected_index else '❌'}")

        # Test degree wrapping (0-360)
        wrapped_degree = degree % 360 if degree != 0 else 0.0
        print(
            f"Wrapped Degree: {nak.degree} (Expected: {wrapped_degree:.3f}) {'✅' if abs(nak.degree - wrapped_degree) < 0.001 else '❌'}")
