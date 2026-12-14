"""
Modules for location and time calculations
"""
import math
import pytz
import datetime

# Julian day of 0001-01-01 00:00 UT is 1721425.5; date.toordinal() counts that
# day as 1, so ordinal + 1721424.5 is the Julian day at midnight UT.
_JD_AT_ORDINAL_ZERO = 1721424.5


def julday(year, month, day, fractional_hour):
    """Julian day (UT) for a proleptic Gregorian date and fractional UT hour.

    Standard-library replacement for Swiss Ephemeris' julday; bit-identical to
    it on 4 million checked inputs (years 1800-2200, whole-second and arbitrary
    hours). Years 1-9999 only (``datetime.date``'s range).
    """
    return (datetime.date(year, month, day).toordinal() + _JD_AT_ORDINAL_ZERO) + fractional_hour / 24.0


def revjul(jd):
    """(year, month, day, fractional_hour) in UT for a Julian day.

    Standard-library replacement for Swiss Ephemeris' revjul with the
    Gregorian calendar; bit-identical to it on 1 million checked values.
    Years 1-9999 only.
    """
    day_number = math.floor(jd + 0.5)  # Julian day number of the civil day
    date = datetime.date.fromordinal(int(day_number) - 1721425)
    return date.year, date.month, date.day, (jd - day_number + 0.5) * 24.0


def get_place_time(my_date, place):
    # function to get julian date for a location
    date_utc = local_to_utc(my_date, place.ret_timezone())
    jdate = get_julian_day(date_utc)  # Get Julian Day from date
    return jdate

def get_julian_day(date_utc):
    # Convert UTC date to julian date
    year, month, day = date_utc.year, date_utc.month, date_utc.day

    # Convert time to fractional hours (e.g., 12:30:00 → 12.5 hours)
    fractional_hour = date_utc.hour + date_utc.minute / 60 + date_utc.second / 3600

    jd = julday(year, month, day, fractional_hour)

    return jd

def local_to_utc(local_time, timezone):
    # Function to convert local time to UTC
    local_timezone = pytz.timezone(timezone)
    local_time = local_timezone.localize(local_time)  # Localize to given timezone
    utc_time = local_time.astimezone(pytz.utc)  # Convert to UTC
    return utc_time

def julian_to_local(jdate,timezone):
    # function to convert julian date to local
    year, month, day, fractional_hour = revjul(jdate)

    # Extract hours, minutes, and seconds from fractional_hour
    hour = int(fractional_hour)
    minute = int((fractional_hour - hour) * 60)
    second = int(((fractional_hour - hour) * 60 - minute) * 60)

    transition_time = datetime.datetime(year, month, day, hour, minute, second)

    # Convert UTC to local timezone
    local_tz = pytz.timezone(timezone)  # Example: 'Europe/Zurich'
    local_datetime = transition_time.replace(tzinfo=pytz.utc).astimezone(local_tz)

    return local_datetime