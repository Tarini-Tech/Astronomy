"""
Timeline building and panchang element processing
"""
import heapq
from astronomy.generic.logging_config import get_logger
from astronomy.generic.location import julian_to_local
from astronomy.astrology.muhurat import Muhurat
from astronomy.astrology.nakshatra import Nakshatra

logger = get_logger("panchang-service.timeline")


def build_panchang_elements_list(muhurat, sunrise_jd, next_sunrise_jd, timezone_str):
    """
    Build a structured list of panchang elements (tithi, nakshatra, karana, yoga, vaara)
    with start and end times for each occurrence during the day (sunrise to next sunrise).
    Also includes special yogas and doshas with their timings.
    
    Args:
        muhurat (Muhurat): Muhurat object with panchang calculations
        sunrise_jd (float): Julian date of sunrise
        next_sunrise_jd (float): Julian date of next day's sunrise
        timezone_str (str): Timezone string (e.g., 'Asia/Kolkata')
        
    Returns:
        dict: Dictionary with two main keys:
            - 'panchang_elements': Dict with keys 'tithi', 'nakshatra', 'karana', 'yoga', 'vaara'
              Each containing a list of dicts with 'name', 'start_time', 'end_time'
            - 'yogas_doshas': Dict with keys 'supportive_yogas' and 'prohibitive_doshas'
              Each containing a list of dicts with 'name', 'start_time', 'end_time', 'panchang_combination'
    """
    try:
        # Get panchang list from Muhurat object
        logger.info("Building panchang elements list with time ranges")
        pchg_list = muhurat.get_panchang_list()
        
        # Initialize tracking dictionaries for each panchang element
        panchang_elements = {
            'tithi': [],
            'nakshatra': [],
            'karana': [],
            'yoga': [],
            'vaara': []
        }
        
        # Track the current value and start time for each element
        current_elements = {}
        
        # Track special yogas and doshas with their timings
        # Store list of periods for each yoga/dosha to handle non-consecutive occurrences
        yoga_dosha_periods = {}  # Key: yoga_name, Value: list of {start_jd, end_jd, panchang_combo}
        segments = []  # facts per panchang segment, for the backend's yogas
        
        # Format datetime helper
        def format_datetime(jd, tz_str):
            """Convert Julian date to formatted string: dd-mm-yyyy hh:mm"""
            dt = julian_to_local(jd, tz_str)
            return dt.strftime('%d-%m-%Y %H:%M')
        
        # Process each panchang entry from the list
        for pchg_entry in pchg_list:
            try:
                jd_start, jd_end, pchg_obj, score, description1, description2 = pchg_entry
                
                # Skip entries that start at or after next sunrise (they belong to the next day)
                if jd_start >= next_sunrise_jd:
                    logger.debug(f"Skipping panchang entry starting at JD {jd_start:.6f} (>= next sunrise {next_sunrise_jd:.6f})")
                    continue
                
                # Get panchang elements from the panchang object
                tithi = pchg_obj.ret_tithi()
                # A tithi name alone ('Panchami') is ambiguous — the ontology,
                # and every classical rule keyed on a tithi, distinguishes
                # Shukla from Krishna. Callers already read this key off the
                # tithi entries; it simply was never written, so they all saw
                # 'Unknown'.
                try:
                    paksha = pchg_obj.ret_paksha()
                except Exception:
                    paksha = None
                nakshatra = pchg_obj.ret_nakshatra()
                karana = pchg_obj.ret_karana()
                yoga = pchg_obj.ret_yoga()
                vaar = pchg_obj.ret_vaar()
                
                # Special yogas and doshas are interpretation: the private
                # backend adds them to yogas_doshas from these segments. The
                # engine returns none.
                _sun_nak = Nakshatra(pchg_obj.pchg_sun_position)
                segments.append({
                    'start_jd': jd_start, 'end_jd': jd_end,
                    'tithi': tithi, 'tithi_num': pchg_obj.pchg_tithi.get_tithi_num(),
                    'paksha': paksha, 'nakshatra': nakshatra, 'karana': karana,
                    'yoga': yoga, 'vaar': vaar, 'var_num': pchg_obj.pchg_vaar.get_var_num(),
                    'nakshatra_num': pchg_obj.pchg_nakshatra.get_nakshatra_num(),
                    'sun_nakshatra': _sun_nak.get_nakshatra(),
                    'sun_nakshatra_num': _sun_nak.get_nakshatra_num(),
                    'moon_longitude': pchg_obj.pchg_moon_position,
                    'sun_longitude': pchg_obj.pchg_sun_position,
                })
                score_yoga, description_supportive, description_prohibitive = 0, "", ""
                
                # Track supportive yogas
                if description_supportive:
                    for yoga_line in description_supportive.split('\n'):
                        yoga_line = yoga_line.strip()
                        if yoga_line:
                            # Create unique key for this yoga
                            yoga_key = yoga_line
                            
                            if yoga_key not in yoga_dosha_periods:
                                # First occurrence - create new period
                                yoga_dosha_periods[yoga_key] = {
                                    'type': 'supportive',
                                    'periods': [{
                                        'start_jd': jd_start,
                                        'end_jd': jd_end,
                                        'panchang_combination': f"{tithi}, {nakshatra}, {karana}, {yoga}, {vaar}"
                                    }]
                                }
                            else:
                                # Check if this period is consecutive with the last period
                                last_period = yoga_dosha_periods[yoga_key]['periods'][-1]
                                # Consider consecutive if the gap is very small (< 1 minute = 1/1440 days)
                                if abs(last_period['end_jd'] - jd_start) < (1 / 1440):
                                    # Merge with last period - extend end time
                                    last_period['end_jd'] = jd_end
                                else:
                                    # Non-consecutive - create new period
                                    yoga_dosha_periods[yoga_key]['periods'].append({
                                        'start_jd': jd_start,
                                        'end_jd': jd_end,
                                        'panchang_combination': f"{tithi}, {nakshatra}, {karana}, {yoga}, {vaar}"
                                    })
                
                # Track prohibitive yogas/doshas
                if description_prohibitive:
                    for dosha_line in description_prohibitive.split('\n'):
                        dosha_line = dosha_line.strip()
                        if dosha_line:
                            # Create unique key for this dosha
                            dosha_key = dosha_line
                            
                            if dosha_key not in yoga_dosha_periods:
                                # First occurrence - create new period
                                yoga_dosha_periods[dosha_key] = {
                                    'type': 'prohibitive',
                                    'periods': [{
                                        'start_jd': jd_start,
                                        'end_jd': jd_end,
                                        'panchang_combination': f"{tithi}, {nakshatra}, {karana}, {yoga}, {vaar}"
                                    }]
                                }
                            else:
                                # Check if this period is consecutive with the last period
                                last_period = yoga_dosha_periods[dosha_key]['periods'][-1]
                                # Consider consecutive if the gap is very small (< 1 minute = 1/1440 days)
                                if abs(last_period['end_jd'] - jd_start) < (1 / 1440):
                                    # Merge with last period - extend end time
                                    last_period['end_jd'] = jd_end
                                else:
                                    # Non-consecutive - create new period
                                    yoga_dosha_periods[dosha_key]['periods'].append({
                                        'start_jd': jd_start,
                                        'end_jd': jd_end,
                                        'panchang_combination': f"{tithi}, {nakshatra}, {karana}, {yoga}, {vaar}"
                                    })
                
                # Check for changes in each element and record transitions.
                # The third tuple slot is per-element extra fields carried onto
                # the emitted entry (only tithi has any today: its paksha).
                for element_name, element_value, extra in [
                    ('tithi', tithi, {'paksha': paksha}),
                    ('nakshatra', nakshatra, {}),
                    ('karana', karana, {}),
                    ('yoga', yoga, {}),
                    ('vaara', vaar, {})
                ]:
                    if element_name not in current_elements:
                        # First occurrence - start tracking
                        current_elements[element_name] = {
                            'value': element_value,
                            'start_jd': jd_start,
                            'extra': extra
                        }
                    elif current_elements[element_name]['value'] != element_value:
                        # Element changed - close previous and start new
                        panchang_elements[element_name].append({
                            'name': current_elements[element_name]['value'],
                            'start_time': format_datetime(current_elements[element_name]['start_jd'], timezone_str),
                            'end_time': format_datetime(jd_start, timezone_str),
                            'start_jd': current_elements[element_name]['start_jd'],
                            'end_jd': jd_start,
                            **current_elements[element_name].get('extra', {})
                        })

                        # Start tracking new element
                        current_elements[element_name] = {
                            'value': element_value,
                            'start_jd': jd_start,
                            'extra': extra
                        }
                
            except Exception as e:
                logger.error(f"Error processing panchang entry for element tracking: {str(e)}")
                continue
        
        # Close remaining open elements (they extend to next sunrise)
        for element_name, element_data in current_elements.items():
            panchang_elements[element_name].append({
                'name': element_data['value'],
                'start_time': format_datetime(element_data['start_jd'], timezone_str),
                'end_time': format_datetime(next_sunrise_jd, timezone_str),
                'start_jd': element_data['start_jd'],
                'end_jd': next_sunrise_jd,
                **element_data.get('extra', {})
            })
        
        # Apply default times: if start time is missing, use sunrise; if end time is missing, use next sunrise
        for element_name, elements_list in panchang_elements.items():
            for element in elements_list:
                # Ensure start time defaults to sunrise if somehow missing
                if element['start_jd'] < sunrise_jd or element['start_jd'] is None:
                    element['start_jd'] = sunrise_jd
                    element['start_time'] = format_datetime(sunrise_jd, timezone_str)
                
                # Ensure end time defaults to next sunrise if somehow missing or beyond
                if element['end_jd'] > next_sunrise_jd or element['end_jd'] is None:
                    element['end_jd'] = next_sunrise_jd
                    element['end_time'] = format_datetime(next_sunrise_jd, timezone_str)
        
        # Build structured yoga and dosha lists with timings
        # Flatten the periods structure - each period becomes a separate entry
        yogas_doshas = {
            'supportive_yogas': [],
            'prohibitive_doshas': []
        }
        
        for yoga_name, yoga_data in yoga_dosha_periods.items():
            # Each yoga/dosha may have multiple non-consecutive periods
            for period in yoga_data['periods']:
                yoga_entry = {
                    'name': yoga_name,
                    'start_time': format_datetime(period['start_jd'], timezone_str),
                    'end_time': format_datetime(period['end_jd'], timezone_str),
                    'start_jd': period['start_jd'],
                    'end_jd': period['end_jd'],
                    'panchang_combination': period['panchang_combination']
                }
                
                if yoga_data['type'] == 'supportive':
                    yogas_doshas['supportive_yogas'].append(yoga_entry)
                else:
                    yogas_doshas['prohibitive_doshas'].append(yoga_entry)
        
        # Sort yogas and doshas by start time
        yogas_doshas['supportive_yogas'].sort(key=lambda x: x['start_jd'])
        yogas_doshas['prohibitive_doshas'].sort(key=lambda x: x['start_jd'])
        
        logger.info(f"Panchang elements built - Tithi: {len(panchang_elements['tithi'])}, "
                   f"Nakshatra: {len(panchang_elements['nakshatra'])}, "
                   f"Karana: {len(panchang_elements['karana'])}, "
                   f"Yoga: {len(panchang_elements['yoga'])}, "
                   f"Vaara: {len(panchang_elements['vaara'])}, "
                   f"Supportive Yogas: {len(yogas_doshas['supportive_yogas'])}, "
                   f"Prohibitive Doshas: {len(yogas_doshas['prohibitive_doshas'])}")
        
        return {
            'panchang_elements': panchang_elements,
            'yogas_doshas': yogas_doshas,
            'segments': segments,
        }
        
    except Exception as e:
        logger.error(f"Error building panchang elements list: {str(e)}")
        return {
            'panchang_elements': {
                'tithi': [],
                'nakshatra': [],
                'karana': [],
                'yoga': [],
                'vaara': []
            },
            'yogas_doshas': {
                'supportive_yogas': [],
                'prohibitive_doshas': []
            }
        }


def generate_day_timeline(latitude, longitude, timezone_str, place, sunrise_jd, next_sunrise_jd):
    """
    Generate comprehensive day timeline with all astrological transitions and boundaries.
    
    Args:
        latitude (float): Geographic latitude
        longitude (float): Geographic longitude  
        timezone_str (str): Timezone string (e.g., 'Asia/Kolkata')
        place: Place object
        sunrise_jd: Julian date of sunrise
        next_sunrise_jd: Julian date of next day's sunrise
        
    Returns:
        dict: Complete timeline with all transitions sorted chronologically
    """
    try:
        # Convert sunrise times to datetime for Muhurat object
        sunrise_dt = julian_to_local(sunrise_jd, timezone_str)
        next_sunrise_dt = julian_to_local(next_sunrise_jd, timezone_str)
        
        # Create Muhurat object once for all calculations
        logger.info("Creating Muhurat object for panchang and timeline construction")
        
        muhurat = Muhurat(
            syear=sunrise_dt.year, smonth=sunrise_dt.month, sday=sunrise_dt.day,
            eyear=next_sunrise_dt.year, emonth=next_sunrise_dt.month, eday=next_sunrise_dt.day,
            shh=sunrise_dt.hour, smm=sunrise_dt.minute, sss=sunrise_dt.second,
            ehh=next_sunrise_dt.hour, emm=next_sunrise_dt.minute, ess=next_sunrise_dt.second,
            place=place
        )
        
        # Build structured panchang list with start/end times for each element and yogas/doshas
        result = build_panchang_elements_list(muhurat, sunrise_jd, next_sunrise_jd, timezone_str)
        
        return result
        
    except Exception as e:
        logger.error(f"Error generating day timeline: {str(e)}")
        return {
            'panchang_elements': {
                'tithi': [],
                'nakshatra': [],
                'karana': [],
                'yoga': [],
                'vaara': []
            },
            'yogas_doshas': {
                'supportive_yogas': [],
                'prohibitive_doshas': []
            }
        }


def build_chronological_timeline_with_energy(day_timeline, muhurat_data, timezone_str, generate_batch_slot_energy_func, sunrise_jd=None, next_sunrise_jd=None):
    """
    Build a chronological timeline of all slots with LLM-generated energy analysis.
    Uses a sweep-line algorithm to merge overlapping time intervals.
    
    Args:
        day_timeline: Timeline data from generate_day_timeline
        muhurat_data: Dictionary from chaughadi.muhurat_data containing muhurats and kaals
        timezone_str: Timezone string
        generate_batch_slot_energy_func: Function to generate batch slot energy
        sunrise_jd: Julian date of current sunrise (start of window)
        next_sunrise_jd: Julian date of next sunrise (end of window)
        
    Returns:
        List of dictionaries, each representing a chronological time slot with:
        - start_time, end_time (formatted strings)
        - start_jd, end_jd (Julian dates)
        - applicable_factors (list of active panchang elements, muhurats, kaals, yogas, doshas)
        - energy, favorable_activities, activities_to_avoid (LLM-generated)
    """
    try:
        from astronomy.generic.location import julian_to_local
        
        logger.info("Building chronological timeline with sweep-line algorithm")
        
        # Extract panchang elements and yogas/doshas
        panchang_elements = day_timeline.get('panchang_elements', {})
        yogas_doshas = day_timeline.get('yogas_doshas', {})
        
        # Collect all time slots from various sources
        slots_list = []
        counter = 0  # For heap ordering when times are equal
        
        # Add chaughadi table entries
        chaughadi_table = muhurat_data.get('chaughadi_table', [])
        for entry in chaughadi_table:
            if 'start_jd' in entry and 'end_jd' in entry and entry['end_jd'] > entry['start_jd']:
                slots_list.append({
                    'id': counter,
                    'source': 'chaughadi',
                    'name': entry.get('name', 'Unknown'),
                    'type': entry.get('type', 'chaughadi'),
                    'start_jd': entry['start_jd'],
                    'end_jd': entry['end_jd'],
                    'data': entry
                })
                counter += 1
        
        # Add special muhurats
        for muhurat_key in ['brahma_muhurat', 'abhijit_muhurat', 'vijaya_muhurat', 'gaudhuli_muhurat']:
            muhurat_entry = muhurat_data.get(muhurat_key, {})
            if muhurat_entry and 'start_jd' in muhurat_entry and 'end_jd' in muhurat_entry and muhurat_entry['end_jd'] > muhurat_entry['start_jd']:
                slots_list.append({
                    'id': counter,
                    'source': 'muhurat',
                    'name': muhurat_entry.get('name', muhurat_key),
                    'type': 'muhurat',
                    'start_jd': muhurat_entry['start_jd'],
                    'end_jd': muhurat_entry['end_jd'],
                    'data': muhurat_entry
                })
                counter += 1
        
        # Add inauspicious kaals
        for kaal_key in ['rahukaal_muhurat', 'gulikakaal_muhurat', 'yamagandakaal_muhurat']:
            kaal_entry = muhurat_data.get(kaal_key, {})
            if kaal_entry and 'start_jd' in kaal_entry and 'end_jd' in kaal_entry and kaal_entry['end_jd'] > kaal_entry['start_jd']:
                slots_list.append({
                    'id': counter,
                    'source': 'kaal',
                    'name': kaal_entry.get('name', kaal_key),
                    'type': 'kaal',
                    'start_jd': kaal_entry['start_jd'],
                    'end_jd': kaal_entry['end_jd'],
                    'data': kaal_entry
                })
                counter += 1
        
        # Add Dur Muhurat (list of periods)
        durmuhurat_list = muhurat_data.get('durmuhurat_muhurat', [])
        if isinstance(durmuhurat_list, list):
            for dur_entry in durmuhurat_list:
                if 'start_jd' in dur_entry and 'end_jd' in dur_entry and dur_entry['end_jd'] > dur_entry['start_jd']:
                    slots_list.append({
                        'id': counter,
                        'source': 'kaal',
                        'name': dur_entry.get('name', 'Dur Muhurat'),
                        'type': 'kaal',
                        'start_jd': dur_entry['start_jd'],
                        'end_jd': dur_entry['end_jd'],
                        'data': dur_entry
                    })
                    counter += 1
        
        logger.info(f"Collected {len(slots_list)} slots from chaughadi, muhurats, and kaals")
        
        # Sweep-line algorithm
        # Flatten all start/end times into events
        events = []
        for slot in slots_list:
            # Start event: +1 (slot becomes active)
            events.append((slot['start_jd'], 1, slot['id'], 'start', slot))
            # End event: -1 (slot becomes inactive)
            events.append((slot['end_jd'], -1, slot['id'], 'end', slot))
        
        # Sort events by time (Julian date)
        # Tie-breaking: end events (-1) come before start events (+1) at the same time
        events.sort(key=lambda x: (x[0], -x[1], x[2]))
        
        logger.info(f"Created {len(events)} events for sweep-line processing")
        
        # Sweep through events and build chronological slots
        active_slot_ids = set()  # Set of slot IDs currently active
        slot_data_map = {slot['id']: slot for slot in slots_list}  # Map slot ID to slot data
        
        merged_slots = []
        prev_time = None
        
        for event_time, event_type, slot_id, event_kind, slot_data in events:
            # If time changed and we have active slots, create a merged slot for the previous period
            if prev_time is not None and event_time > prev_time and active_slot_ids:
                slot_start_jd = prev_time
                slot_end_jd = event_time
                
                # Skip invalid intervals
                if slot_end_jd <= slot_start_jd:
                    continue
                
                # Collect all active factors for this slot
                applicable_factors = []
                
                for active_id in sorted(active_slot_ids):
                    active_slot = slot_data_map[active_id]
                    applicable_factors.append({
                        'name': active_slot['name'],
                        'type': active_slot['type'],
                        'source': active_slot['source']
                    })
                
                # Create merged slot
                merged_slots.append({
                    'start_jd': slot_start_jd,
                    'end_jd': slot_end_jd,
                    'applicable_factors': applicable_factors
                })
            
            # Update active slots based on event type
            if event_kind == 'start':
                active_slot_ids.add(slot_id)
            elif event_kind == 'end':
                active_slot_ids.discard(slot_id)
            
            # Update previous time
            prev_time = event_time
        
        logger.info(f"Sweep-line algorithm produced {len(merged_slots)} chronological slots")
        
        # Add formatted times to each slot
        for slot in merged_slots:
            start_dt = julian_to_local(slot['start_jd'], timezone_str)
            end_dt = julian_to_local(slot['end_jd'], timezone_str)
            slot['start_time'] = start_dt.strftime('%d-%m-%Y %H:%M')
            slot['end_time'] = end_dt.strftime('%d-%m-%Y %H:%M')
        
        # Generate panchang summary for LLM context
        # Use the first value from each panchang element
        panchang_summary = {}
        for element_name in ['tithi', 'nakshatra', 'karana', 'yoga', 'vaara']:
            elements = panchang_elements.get(element_name, [])
            if elements and len(elements) > 0:
                panchang_summary[element_name] = elements[0].get('name', 'Unknown')
            else:
                panchang_summary[element_name] = 'Unknown'
        
        # Generate LLM-based energy analysis for all slots in batch
        energy_results = generate_batch_slot_energy_func(merged_slots, panchang_summary)
        
        # Merge energy results back into slots
        timeline_with_energy = []
        for i, slot in enumerate(merged_slots):
            energy_data = energy_results[i] if i < len(energy_results) else {
                'energy': 'Energy analysis unavailable',
                'favorable_activities': '',
                'activities_to_avoid': '',
                'llm_generated': False
            }
            
            timeline_with_energy.append({
                **slot,
                **energy_data
            })
        
        logger.info(f"Generated {len(timeline_with_energy)} timeline slots with energy analysis")
        return timeline_with_energy
        
    except Exception as e:
        logger.error(f"Error building chronological timeline: {str(e)}")
        return []

