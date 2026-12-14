class PlaceTime:

    def __init__(self,place,jDate):
        self.place = place
        self.julian_day = jDate

    def ret_lat_long(self):
        return self.place.ret_lat_long()

    def ret_timezone(self):
        return self.place.ret_timezone()

    def ret_julianDay(self):
        return self.julian_day