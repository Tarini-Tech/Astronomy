"""
Module for calculating the current Hindu calendar eras (Samvat) from a given date.

Supported eras:
  - Vikram Samvat  : lunisolar, new year at Chaitra Shukla Pratipada (Mar–Apr)
  - Shaka Samvat   : solar (Indian National Calendar), new year Mar 22 / Mar 21 (leap)
  - Gujarati Samvat: lunisolar, same year count as Vikram but new year at
                     Kartik Shukla Pratipada / Bestu Varas (Oct–Nov, day after Diwali)

All calculations use the Amanta month system (month starts at Shukla Pratipada)
because both Vikram and Gujarati year boundaries coincide with Amanta month starts.
"""
from .month import MonthCalculator
from muhurat_core.generic.location import revjul
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

# Months in Jan–Feb of year GY: Chaitra of GY hasn't happened yet → VS = GY + 56.
# Months in May–Dec of year GY: Chaitra has definitely passed   → VS = GY + 57.
# Months in Mar–Apr: ambiguous, resolved by Amanta month name.
_VIKRAM_AMBIGUOUS_GREG_MONTHS = {3, 4}

# Amanta months before Kartik Shukla Pratipada (Bestu Varas).
# These run from Chaitra through Ashwin (spring to early autumn).
_GUJARATI_PRE_YEAR_MONTHS = {
    "Chaitra", "Vaishakha", "Jyeshtha", "Ashadha",
    "Shravana", "Bhadrapada", "Ashwin"
}


class Samvat:
    """Calculate Vikram, Shaka, and Gujarati Samvat years for a given date."""

    def __init__(self, place, current_jd, amanta_month_name=None):
        """
        Args:
            place: Place object with latitude/longitude (used only when
                   amanta_month_name is not provided).
            current_jd: Julian date of the moment to evaluate.
            amanta_month_name: Amanta month name string from MonthCalculator
                               (e.g. "Chaitra", "Kartika"). When omitted,
                               MonthCalculator is called internally.
        """
        self.place = place
        self.current_jd = current_jd


        year, month, day, _ = revjul(current_jd)
        self._greg_year = int(year)
        self._greg_month = int(month)
        self._greg_day = int(day)

        if amanta_month_name is None:
            amanta_month_name = self._fetch_amanta_month()

        self._amanta_month = amanta_month_name
        self.vikram_samvat = self._calculate_vikram_samvat()
        self.shaka_samvat = self._calculate_shaka_samvat()
        self.gujarati_samvat = self._calculate_gujarati_samvat()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _fetch_amanta_month(self):
        month_result = MonthCalculator(self.place, self.current_jd).get_month_names()
        if month_result is None:
            logger.error("Samvat: MonthCalculator returned None; defaulting to empty month")
            return ""
        return month_result["amanta"]["month_name"]

    def _calculate_vikram_samvat(self):
        """
        Vikram new year = Chaitra Shukla Pratipada (start of Chaitra Amanta month).

        Rule:
          - Greg month 1–2  → always before Chaitra this GY → GY + 56
          - Greg month 5–12 → always after  Chaitra this GY → GY + 57
          - Greg month 3–4  → ambiguous: use Amanta month name
              "Chaitra*" → GY + 57, anything else (Phalguna) → GY + 56
        """
        if self._greg_month <= 2:
            return self._greg_year + 56
        if self._greg_month >= 5:
            return self._greg_year + 57
        # March or April — check whether Chaitra Amanta month has started
        if self._amanta_month.startswith("Chaitra"):
            return self._greg_year + 57
        return self._greg_year + 56

    def _calculate_shaka_samvat(self):
        """
        Shaka new year = March 22 (non-leap) or March 21 (leap Gregorian year).
        """
        year = self._greg_year
        is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
        new_year_day = 21 if is_leap else 22
        after_new_year = (
            self._greg_month > 3
            or (self._greg_month == 3 and self._greg_day >= new_year_day)
        )
        return year - 78 if after_new_year else year - 79

    def _calculate_gujarati_samvat(self):
        """
        Gujarati new year = Kartik Shukla Pratipada (start of Kartika Amanta month).

        Months Chaitra through Ashwin are before Bestu Varas → GS = VS − 1.
        Months Kartika through Phalguna are after  Bestu Varas → GS = VS.

        Uses startswith() to handle Adhikmas variants (e.g. "Ashwin Adhikmas").
        """
        in_pre_year = any(
            self._amanta_month.startswith(m) for m in _GUJARATI_PRE_YEAR_MONTHS
        )
        return self.vikram_samvat - 1 if in_pre_year else self.vikram_samvat

    # ------------------------------------------------------------------
    # Public getters
    # ------------------------------------------------------------------

    def get_vikram_samvat(self):
        return self.vikram_samvat

    def get_shaka_samvat(self):
        return self.shaka_samvat

    def get_gujarati_samvat(self):
        return self.gujarati_samvat

    def get_all_samvat(self):
        return {
            "vikram_samvat": self.vikram_samvat,
            "shaka_samvat": self.shaka_samvat,
            "gujarati_samvat": self.gujarati_samvat,
        }


def get_samvat(place, current_jd, amanta_month_name=None):
    """
    Convenience function returning a dict of all three Samvat years.

    Args:
        place: Place object.
        current_jd: Julian date.
        amanta_month_name: Optional Amanta month name (skips MonthCalculator call).

    Returns:
        dict with keys 'vikram_samvat', 'shaka_samvat', 'gujarati_samvat'.
    """
    return Samvat(place, current_jd, amanta_month_name).get_all_samvat()
    