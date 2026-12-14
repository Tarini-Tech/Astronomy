import datetime
import heapq
from concurrent.futures import ThreadPoolExecutor, wait, as_completed
import os
from muhurat_core.generic.secret_manager import get_secure_config

from muhurat_core.generic.place import Place
from muhurat_core.generic.location import get_place_time, julian_to_local
from .panchang import Panchang
from .ephemeris import get_sunrise
from .kundali import PersonKundali
from .transitions import calculate_panchang_transitions, calculate_ascendant_transitions, \
    calculate_sunrise_transitions

# Import centralized logging
from muhurat_core.generic.logging_config import get_logger

logger = get_logger("muhurat")

# Initialize secure configuration
secure_config = None
try:
    secure_config = get_secure_config()
    logger.info(" Muhurat using secure configuration")
except Exception as e:
    logger.warning(f"Secret Manager unavailable: {str(e)}")

class Muhurat:

    def validate_date(self,year, month, day,hh=0,mm=0,ss=0):
        if year < 1 or month < 1 or year < 1900:
            return False,None
        try:
            sdate = datetime.datetime(year, month, day, hh, mm, ss)
            return True, sdate
        except Exception:
            return False, None

    def asc_num(self,asc_name):
        asc = {
            "Aries": 1,
            "Taurus": 2,
            "Gemini": 3,
            "Cancer": 4,
            "Leo": 5,
            "Virgo": 6,
            "Libra": 7,
            "Scorpio": 8,
            "Sagittarius": 9,
            "Capricorn": 10,
            "Aquarius": 11,
            "Pisces": 12
        }
        return asc[asc_name]

    def eval_panchak(self, panchak_num):
        """Kept for callers; the rule lives in muhurat_core.interpretation.panchak."""
        from muhurat_core.interpretation.panchak import panchak_name
        return panchak_name(panchak_num)

    def get_panchang_details(self, jd, jd_next):
        """
        Calculate panchang_service details and suitability score for a given time period.

        Args:
            jd (float): Julian day number for start time
            jd_next (float): Julian day number for end time

        Returns:
            tuple: (jd, jd_next, panchang_object, score, description)
        """
        # Create panchang_service object
        pchg = Panchang(self.place, jd)

        # Initialize score and description
        score = 0
        description = []

        # Convert Julian dates to local time
        start_time = julian_to_local(jd, self.place.ret_timezone())
        end_time = julian_to_local(jd_next, self.place.ret_timezone())

        # Check if duration is at least 48 minutes
        duration_minutes = (end_time - start_time).total_seconds() / 60
        if duration_minutes < 30:
            description.append("Duration less than 48 minutes - not suitable")
            return jd, jd_next, pchg, 0, "insufficient", "\n".join(description)

        return jd,jd_next, pchg, 0,"",""

    def __init__(self,
                 syear: int, smonth: int, sday: int,
                 eyear: int, emonth: int, eday: int,
                 shh: int = None, smm: int = None, sss: int = None,
                 ehh: int = None, emm: int = None, ess: int = None,
                 city: str = None,
                 state: str = None, country: str = None,
                 place: Place = None):

        # Validate dates (existing code)
        if shh is None:
            shh = 0
            smm = 0
            sss = 1

        valid, start_date = self.validate_date(syear, smonth, sday, shh, smm, sss)
        if not valid:
            logger.error("Invalid start date %s:%s:%s %s:%s:%s", sday, smonth, syear, shh, smm, sss)
            return

        if ehh is None:
            ehh = 23
            emm = 59
            ess = 59
        valid, end_date = self.validate_date(eyear, emonth, eday, ehh, emm, ess)
        if not valid:
            logger.error("Invalid end date %s:%s:%s %s:%s:%s", eday, emonth, eyear, ehh, emm, ess)
            return

        try:
            # If place object is provided, use it directly
            if place is not None:
                self.place = place
            else:
                # Otherwise, create Place from city, state, country
                if city is None:
                    raise ValueError("Either 'place' or 'city' must be provided")
                self.place = Place(city, state, country)
            
            self.tz = self.place.ret_timezone()
        except Exception as e:
            logger.error(f"Error in Place object creation: {str(e)}")
            return

        # Calculate date ranges
        self.start_date = get_place_time(start_date, self.place)
        self.start_date_jd = get_sunrise(self.start_date, self.place.latitude, self.place.longitude)
        self.end_date = get_place_time(end_date, self.place)
        self.end_date_jd = get_sunrise(self.end_date, self.place.latitude, self.place.longitude)


        # FIXED: Use ThreadPoolExecutor with limited workers for Cloud test_interface
        max_workers = min(4, os.cpu_count() or 1)  # Limit to 4 threads max

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            logger.info(f"Starting concurrent calculations with {max_workers} workers")

            # Submit tasks
            sunrise_future = executor.submit(
                calculate_sunrise_transitions,
                self.place,
                self.start_date_jd,
                self.end_date_jd
            )
            panchang_future = executor.submit(
                calculate_panchang_transitions,
                self.place,
                self.start_date_jd,
                self.end_date_jd
            )

            # Wait for both to complete with timeout
            try:
                wait([sunrise_future, panchang_future], timeout=30)  # 30 second timeout

                # Get results
                sunrise_changes = sunrise_future.result(timeout=5)
                tithi_changes, karana_changes, yoga_changes, nak_changes = panchang_future.result(timeout=5)

                logger.info("Concurrent calculations completed successfully")

            except Exception as e:
                logger.error(f"Error in concurrent calculations: {str(e)}")
                # Fallback to sequential processing
                logger.info("Falling back to sequential processing")
                sunrise_changes = calculate_sunrise_transitions(self.place, self.start_date_jd, self.end_date_jd)
                tithi_changes, karana_changes, yoga_changes, nak_changes = calculate_panchang_transitions(
                    self.place, self.start_date_jd, self.end_date_jd
                )

        # Process results (existing logic)
        pheap = []
        seen = set()

        # Combine all changes into priority queue
        for changes in [karana_changes, nak_changes, yoga_changes, sunrise_changes]:
            for change in changes:
                if change[0] not in seen:
                    heapq.heappush(pheap, change[0])
                    seen.add(change[0])

        self.pchg_list = []

        # FIXED: Use ThreadPoolExecutor for panchang_service details with smaller worker pool
        max_detail_workers = min(2, len(pheap))  # Even more conservative for detail processing

        if len(pheap) > 1:
            with ThreadPoolExecutor(max_workers=max_detail_workers) as executor:
                logger.info(f"Processing {len(pheap) - 1} panchang_service details with {max_detail_workers} workers")

                # Submit panchang_service detail tasks
                panchang_futures = []
                while len(pheap) > 1:
                    jd = heapq.heappop(pheap)
                    future = executor.submit(self.get_panchang_details, jd, pheap[0])
                    panchang_futures.append(future)

                # Collect results as they complete
                for future in as_completed(panchang_futures, timeout=60):  # 60 second timeout
                    try:
                        result = future.result(timeout=10)  # 10 second per task timeout
                        if result:
                            self.pchg_list.append(result)
                    except Exception as e:
                        logger.error(f"Error processing panchang_service detail: {str(e)}")
                        continue

        # Sort results by start time
        self.pchg_list.sort(key=lambda x: x[0], reverse=False)
        logger.info(f"Processed {len(self.pchg_list)} panchang_service entries")
        self.kundali = []
        self.muh_list = []

    # evaluate list of panchangs for event
    def evalute_panchang(self, event, suitability_matrix=None):

        self.event = event

        # get suitability matrix
        if suitability_matrix:
            self.suitability_matrix = suitability_matrix
            logger.info(f"Using externally provided suitability matrix for {event}")

        # Score mapping
        score_map = {
            "excellent": 10,
            "good": 7,
            "neutral": 5,
            "avoid": -10,
            "not allowed": -100
        }

        pchg_list_upd = []

        for i, panchang_entry in enumerate(self.pchg_list):
            score = 0
            description = []

            jd_start = panchang_entry[0]
            jd_end = panchang_entry[1]
            pchg = panchang_entry[2]

            # get panchang_service elements
            tithi = pchg.ret_tithi()
            nakshatra = pchg.ret_nakshatra()
            karana = pchg.ret_karana()
            yoga = pchg.ret_yoga()
            vaar = pchg.ret_vaar()

            # Calculate score for each element
            if tithi in self.suitability_matrix.get("tithi", {}):
                score += score_map[self.suitability_matrix['tithi'][tithi]['suitability']]
                description.append(
                    f"Tithi: {tithi} - {self.suitability_matrix['tithi'][tithi]['suitability']}: {self.suitability_matrix['tithi'][tithi]['reference']}")


            if nakshatra in self.suitability_matrix.get("nakshatra", {}):
                score += score_map[self.suitability_matrix['nakshatra'][nakshatra]['suitability']]
                description.append(
                    f"Nakshatra: {nakshatra} - {self.suitability_matrix['nakshatra'][nakshatra]['suitability']}: {self.suitability_matrix['nakshatra'][nakshatra]['reference']}")

            if karana in self.suitability_matrix.get("karana", {}):
                score += score_map[self.suitability_matrix['karana'][karana]['suitability']]
                description.append(
                    f"Karana: {karana} - {self.suitability_matrix['karana'][karana]['suitability']}: {self.suitability_matrix['karana'][karana]['reference']}")

            if yoga in self.suitability_matrix.get("yoga", {}):
                score += score_map[self.suitability_matrix['yoga'][yoga]['suitability']]
                description.append(
                    f"Yoga: {yoga} - {self.suitability_matrix['yoga'][yoga]['suitability']}: {self.suitability_matrix['yoga'][yoga]['reference']}")

            if vaar in self.suitability_matrix.get("weekday", {}):
                score += score_map[self.suitability_matrix['weekday'][vaar]['suitability']]
                description.append(
                    f"Vaar: {vaar} - {self.suitability_matrix['weekday'][vaar]['suitability']}: {self.suitability_matrix['weekday'][vaar]['reference']}")

            from muhurat_core.interpretation.special_yogas import check_special_yogas
            score_adj, desc_supportive, desc_prohibitive = check_special_yogas(pchg)
            score += score_adj
            if desc_supportive:
                description.append(desc_supportive)
            if desc_prohibitive:
                description.append(desc_prohibitive)

            description = "\n".join(description)


            pchg_entry = (jd_start,
                          jd_end,
                          pchg,
                          score,
                          description)

            pchg_list_upd.append(pchg_entry)

        # Sort pchg_list by score in descending order
        pchg_list_upd.sort(key=lambda x: x[3], reverse=True)  # x[3] is the score in the tuple
        self.pchg_list = pchg_list_upd
        self.calculate_muhurats()
        logger.info(f"Panchang count: {len(self.pchg_list)}\nMuhurat count:{len(self.muh_list)}")

    # retrieve list of panchangs
    def get_panchang_list(self):
        return self.pchg_list

    def get_pchg_list_values(self):
        """
        Return the panchang list without the panchang objects

        Returns:
            list: List of tuples with (jd_start, jd_end, score, description)
                  excluding the panchang object
        """
        pchg_list_values = []

        for panchang_entry in self.pchg_list:
            # Extract all elements except the panchang object at index 2
            jd_start = julian_to_local(panchang_entry[0],self.tz)
            jd_end = julian_to_local(panchang_entry[1],self.tz)
            score = panchang_entry[3]
            description = panchang_entry[4]
            pchg_list_values.append((jd_start, jd_end, score,description))

        return pchg_list_values

    def get_muh_list_values(self):
        """
        Return the muhurat list without the panchang objects

        Returns:
            list: List of tuples with (start_time, end_time, asc_name, score, description)
                  excluding the panchang object
        """
        muh_list_values = []
        if self.muh_list is None:
            logger.info("No muhurats present")
            return None

        for muhurat_entry in self.muh_list:
            # Extract all elements except the panchang object at index 2
            start_time = muhurat_entry[0]
            end_time = muhurat_entry[1]
            # Skip panchang object at index 2
            asc_name = muhurat_entry[3]
            score = muhurat_entry[4]
            description = muhurat_entry[5]
            logger.info(f"{start_time}, {end_time}, {asc_name},{score}, {description}")
            muh_list_values.append((start_time, end_time, asc_name, score, description))

        return muh_list_values

    def calculate_muhurats (self, pchg_list=None):
        """
        Process panchak adjustments for all panchang_service entries

        Args:
            pchg_list: List of panchangs

        Returns:
            list: Updated pchg_list with panchak adjustments and re-sorted by score
        """
        logger.info("Processing ascendants and panchak for each panchang_service entry...")

        if self.pchg_list == None:
            logger.info("No panchangs present")

        pchg_list = self.pchg_list
        logger.info(f"total panchangs to be evaluated {len(pchg_list)}")

        self.muh_list = []

        for i, panchang_entry in enumerate(pchg_list):
            jd_start = panchang_entry[0]
            jd_end = panchang_entry[1]
            pchg = panchang_entry[2]
            current_score = panchang_entry[3]
            description = panchang_entry[4]

            try:
                # Calculate ascendant transitions for this time period
                asc_transitions = calculate_ascendant_transitions(self.place, jd_start, jd_end)

                if not asc_transitions:
                    logger.warning(f"No ascendant transitions found for panchang_service entry {i}")
                    continue

                # Check panchak for each ascendant

                for j, asc_transition in enumerate(asc_transitions):
                    if len(asc_transition) >= 2:  # Ensure we have [jd, asc_name, ...]

                        asc_start_time = asc_transition[0]
                        asc_name = asc_transition[1]

                        # Determine end time for this ascendant
                        if j + 1 < len(asc_transitions):
                            # Use start time of next ascendant as end time
                            asc_end_time = asc_transitions[j + 1][0]
                        else:
                            # For the last ascendant, use the end time of the panchang_service slot
                            asc_end_time = jd_end

                        # Calculate panchak
                        from muhurat_core.interpretation.panchak import panchak_base
                        panchak_value = (panchak_base(pchg) + self.asc_num(asc_name)) % 9
                        panchak_name = self.eval_panchak(panchak_value)

                        logger.debug(
                            f"Ascendant {asc_name}: panchak_value={panchak_value}, panchak_name={panchak_name}")

                        # Check if panchak is problematic
                        if panchak_name != "Good" and self.suitability_matrix != "":
                            # Get panchak severity
                            panchak_deduction = self.get_panchak_severity(panchak_name)
                                # Update the panchang_service entry in the list
                        elif panchak_name != "Good" and self.suitability_matrix == "":
                        #     get generic panchak severity
                            panchak_deduction = 20
                        else:
                            panchak_deduction = 0

                        # Update the score
                        new_score = current_score - panchak_deduction

                        # Update the description with panchak dosha information
                        panchak_descriptions = [f"Panchak dosha: {panchak_name}"]
                        updated_description = description + "\n" + "\n".join(panchak_descriptions)

                        muh = (julian_to_local(asc_start_time, pchg.ret_timezone()).strftime("%d-%m-%Y %H:%M"),
                               julian_to_local(asc_end_time, pchg.ret_timezone()).strftime("%d-%m-%Y %H:%M"),
                               pchg,
                               asc_name,
                               new_score,
                               updated_description)

                        self.muh_list.append(muh)

            except Exception as e:
                logger.error(f"Error processing ascendants for panchang_service entry {i}: {str(e)}")
                continue

        # Re-sort the list after panchak score adjustments
        logger.info(f"Re-sorting panchang_service list after panchak adjustments... {len(self.muh_list)} entries")
        self.muh_list.sort(key=lambda x: x[3], reverse=True)

    # retrieve muhurat list
    def get_muhurat(self):
        return self.muh_list

    def get_panchak_severity(self, panchak_name):
        """Kept for callers; the rule lives in muhurat_core.interpretation.panchak."""
        from muhurat_core.interpretation.panchak import panchak_severity
        return panchak_severity(panchak_name, self.suitability_matrix)

    def add_kundali(self, tag, kundali:PersonKundali):

        self.kundali.append((tag,kundali))
        self.pchg_list = kundali.eval_suitability(self.pchg_list,tag)
        self.calculate_muhurats(self.pchg_list)
