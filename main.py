import uiautomator2 as u2
from loguru import logger
import time
import sys
import signal
import os
import re
import csv
from datetime import datetime

PACKAGE_NAME = "com.xatori.Plugshare"
HANDLEBAR_ID = "com.xatori.Plugshare:id/handlebar"
RUNNING = True

# Global stats accumulator
TOTAL_PLUG_STATS = {}

# CSV Config
CSV_FILENAME = ""
CSV_FIELDNAMES = ["Station Name", "Plug Type", "Count", "Timestamp"]

def signal_handler(signum, frame):
    global RUNNING
    logger.info(f"Received signal {signum}. Stopping...")
    RUNNING = False

def init_csv():
    global CSV_FILENAME
    # Create filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    CSV_FILENAME = f"plugshare_data_{timestamp}.csv"
    
    try:
        with open(CSV_FILENAME, mode='w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            f.flush()
            os.fsync(f.fileno())
        logger.info(f"Initialized CSV file: {CSV_FILENAME}")
    except Exception as e:
        logger.error(f"Failed to init CSV: {e}")

def log_to_csv(station_name, plug_stats):
    """
    Log station data to CSV.
    plug_stats is a dict: {'J-1772': 2, 'CCS': 1}
    """
    if not CSV_FILENAME: return
    
    try:
        with open(CSV_FILENAME, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
            
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            for p_type, count in plug_stats.items():
                writer.writerow({
                    "Station Name": station_name,
                    "Plug Type": p_type,
                    "Count": count,
                    "Timestamp": timestamp
                })
            f.flush()
            os.fsync(f.fileno())
    except Exception as e:
        logger.error(f"Failed to write to CSV: {e}")

def ensure_foreground(d):
    """Check if app is in foreground and restore if not. Handles false positives."""
    if not RUNNING: return False
    
    start_time = time.time()
    try:
        # Strategy 1: Check UI presence first (Fastest & Most Accurate)
        if d(packageName=PACKAGE_NAME).exists:
            logger.debug(f"Foreground check (Strategy 1) took {time.time() - start_time:.3f}s")
            return True
            
        # Strategy 2: Check app_current (Fallback)
        curr_app = d.app_current()
        pkg = curr_app.get('package')
        
        ignored_pkgs = ["com.phoenix.read", "com.android.systemui"]
        
        if pkg != PACKAGE_NAME:
            if pkg in ignored_pkgs:
                if not d(packageName=PACKAGE_NAME).exists:
                     logger.warning(f"App seems backgrounded ({pkg}). Restoring {PACKAGE_NAME}...")
                     d.app_start(PACKAGE_NAME, stop=False)
                     time.sleep(2)
                     return False
                else:
                    logger.debug(f"Foreground check (Strategy 2 - ignored) took {time.time() - start_time:.3f}s")
                    return True
            else:
                logger.warning(f"App switched to {pkg}. Restoring {PACKAGE_NAME}...")
                d.app_start(PACKAGE_NAME, stop=False)
                time.sleep(2)
                return False
        
        logger.debug(f"Foreground check (Strategy 2) took {time.time() - start_time:.3f}s")
        return True
    except Exception as e:
        logger.error(f"Error checking foreground: {e}")
        return False

def ensure_list_expanded(d):
    """Check if list is expanded to full screen, if not, drag handlebar up."""
    if not RUNNING: return
    
    try:
        handlebar = d(resourceId=HANDLEBAR_ID)
        if handlebar.exists:
            info = handlebar.info
            bounds = info['bounds']
            cy = (bounds['top'] + bounds['bottom']) / 2
            w, h = d.window_size()
            
            if cy > h * 0.35:
                logger.info(f"Handlebar at {cy} (Screen H: {h}). Expanding list...")
                d.drag(w * 0.5, cy, w * 0.5, h * 0.1, duration=0.5)
                time.sleep(1)
    except Exception as e:
        logger.error(f"Error expanding list: {e}")

def slow_scroll_down(d):
    if not RUNNING: return
    logger.info("Initiating slow scroll...")
    ensure_foreground(d)
    try:
        w, h = d.window_size()
        start_x, start_y = w * 0.5, h * 0.75
        end_x, end_y = w * 0.5, h * 0.25
        
        if not RUNNING: return
        d.touch.down(start_x, start_y)
        time.sleep(0.5)
        
        steps = 20
        for i in range(steps):
            if not RUNNING: break
            x = start_x + (end_x - start_x) * (i + 1) / steps
            y = start_y + (end_y - start_y) * (i + 1) / steps
            d.touch.move(x, y)
            time.sleep(0.02) 
            
        if RUNNING: time.sleep(0.5)
        d.touch.up(end_x, end_y)
        logger.info("Scroll gesture completed.")
    except Exception as e:
        logger.error(f"Error during scroll: {e}")
        try: d.touch.up(end_x, end_y)
        except: pass

    if RUNNING:
        time.sleep(0.5) 
        ensure_foreground(d)

def ensure_on_list_page(d):
    """
    Ensure we are on the main list page.
    Checks for the 'handlebar' element. If not found, presses back.
    If back exits the app, restarts the app.
    """
    if not RUNNING: return
    
    max_retries = 5
    for i in range(max_retries):
        if not RUNNING: break
        
        # Check if handlebar exists (indicator of list page)
        if d(resourceId=HANDLEBAR_ID).exists:
            logger.info("Confirmed on List Page.")
            return

        logger.warning(f"Not on list page (Attempt {i+1}/{max_retries}). Going back...")
        d.press("back")
        time.sleep(2)
        
        # Check if app is still in foreground
        if not ensure_foreground(d):
             logger.warning("App exited or crashed. Restarting...")
             d.app_start(PACKAGE_NAME, stop=False)
             time.sleep(5) # Wait for launch
             # After restart, we might need to handle initial prompts or it might land on map
             # Just continue loop to check for handlebar
    
    # Final check
    if not d(resourceId=HANDLEBAR_ID).exists:
        logger.error("Failed to return to list page after multiple attempts. Restarting app from scratch.")
        d.app_stop(PACKAGE_NAME)
        time.sleep(1)
        d.app_start(PACKAGE_NAME, stop=False)
        time.sleep(5)

def extract_plug_stats(d, station_name):
    """Extract plug types and counts from details page."""
    global TOTAL_PLUG_STATS
    
    station_stats = {}
    start_time = time.time()
    
    # We will try to scroll down a few times to ensure we capture all plugs
    # Details page can be long.
    max_scrolls = 2
    
    for scroll_idx in range(max_scrolls + 1):
        try:
            plug_names = d(resourceId="com.xatori.Plugshare:id/plug_name_textview")
            plug_counts = d(resourceId="com.xatori.Plugshare:id/plug_chargers_and_kilowatts_textview")
            
            count = plug_names.count
            logger.debug(f"Details scan {scroll_idx}: Found {count} visible types.")
            
            for i in range(count):
                try:
                    p_name = plug_names[i].get_text()
                    p_info = plug_counts[i].get_text() 
                    
                    match = re.search(r'(\d+)', p_info)
                    if match:
                        num = int(match.group(1))
                    else:
                        num = 0
                    
                    # Store in station_stats (overwriting is fine as name is key)
                    # We want to capture the max set of plugs
                    if p_name not in station_stats:
                        logger.info(f"  -> Type: {p_name} | Count: {num}")
                        station_stats[p_name] = num
                        
                        # Update global only if it's a new entry for this station interaction
                        # Wait, TOTAL_PLUG_STATS is cumulative across ALL stations.
                        # So we should only add to TOTAL when we finish processing this station.
                        # Actually, previous logic was adding immediately. 
                        # To support scrolling (and avoiding double counting if same item stays visible),
                        # we should first gather all unique plugs for this station, 
                        # THEN add to global stats at the end of function.
                        
                except Exception as e:
                    logger.warning(f"Error extracting plug row {i}: {e}")
            
            # Scroll down if not last iteration
            if scroll_idx < max_scrolls:
                w, h = d.window_size()
                d.drag(w * 0.5, h * 0.8, w * 0.5, h * 0.4, duration=0.5)
                time.sleep(1)
                
        except Exception as e:
            logger.error(f"Error extracting stats pass {scroll_idx}: {e}")
            break

    # Add to global stats
    for p_name, num in station_stats.items():
        if p_name in TOTAL_PLUG_STATS:
            TOTAL_PLUG_STATS[p_name] += num
        else:
            TOTAL_PLUG_STATS[p_name] = num

    logger.success(f"Current Total Stats: {TOTAL_PLUG_STATS}")
    logger.debug(f"Total stats extraction took {time.time() - start_time:.3f}s")
    
    # Write to CSV
    log_to_csv(station_name, station_stats)

def main():
    global RUNNING
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    init_csv()
    
    logger.add(sys.stderr, format="{time} {level} {message}", level="INFO")
    logger.info("Starting PlugShare Crawler...")

    # 1. Connect
    try:
        d = u2.connect()
        logger.info(f"Connected to device: {d.serial}")
    except Exception as e:
        logger.error(f"Connection failed: {e}")
        return

    item_name_id = "com.xatori.Plugshare:id/name_textview"
    visited_stations = set()
    total_visited_count = 0
    MAX_STATIONS = 1000
    
    consecutive_no_new_data = 0
    MAX_NO_NEW_DATA = 3
    
    try:
        ensure_foreground(d)
        ensure_on_list_page(d) # Ensure we start on the right page
        ensure_list_expanded(d)
        
        while RUNNING and total_visited_count < MAX_STATIONS:
            ensure_foreground(d)
            if not RUNNING: break

            visible_items = d(resourceId=item_name_id)
            time.sleep(1)
            
            if not visible_items.exists:
                count = 0
            else:
                count = visible_items.count

            logger.info(f"Found {count} visible items on screen.")
            
            if count == 0:
                logger.warning("No items found. trying to scroll...")
                ensure_list_expanded(d)
                slow_scroll_down(d)
                continue

            # Bulk fetch using xpath to avoid N calls
            # Getting all items at once is faster
            # But u2 doesn't have a simple "get all bounds and text" in one call easily without iterating
            # So we iterate, BUT we use the 'visible' items we already found in 'visible_items'
            # However, 'visible_items' is a selector object.
            
            # Let's try iterating the count. 
            # The previous method was actually slow because d(resourceId=..., instance=i) dumps hierarchy EACH TIME.
            
            # FASTEST WAY: Dump hierarchy ONCE, parse XML locally.
            
            xml_str = d.dump_hierarchy()
            import xml.etree.ElementTree as ET
            root = ET.fromstring(xml_str)
            
            item_texts = []
            item_bounds = []
            
            # Find all elements with the resource ID
            # ID: com.xatori.Plugshare:id/name_textview
            target_id = "com.xatori.Plugshare:id/name_textview"
            
            for elem in root.iter():
                if elem.attrib.get('resource-id') == target_id:
                    text = elem.attrib.get('text')
                    bounds_str = elem.attrib.get('bounds') # "[56,1234][1024,1300]"
                    
                    if bounds_str:
                        # Parse bounds
                        try:
                            # Extract numbers
                            coords = re.findall(r'\d+', bounds_str)
                            if len(coords) == 4:
                                bounds = {
                                    'left': int(coords[0]), 
                                    'top': int(coords[1]), 
                                    'right': int(coords[2]), 
                                    'bottom': int(coords[3])
                                }
                                item_texts.append(text)
                                item_bounds.append(bounds)
                        except:
                            pass
                            
            count = len(item_texts)
            logger.info(f"Parsed {count} items from hierarchy dump.")
            
            processed_in_this_view = 0
            
            for i, name in enumerate(item_texts):
                if not RUNNING: break
                if total_visited_count >= MAX_STATIONS:
                    logger.info(f"Reached limit of {MAX_STATIONS} stations.")
                    RUNNING = False
                    break

                if not name: continue
                if name in visited_stations: continue
                
                logger.info(f"Processing item {i} (Total: {total_visited_count + 1}/{MAX_STATIONS}): {name}")
                
                try:
                    # Optimize click: Use cached bounds
                    bounds = item_bounds[i]
                    if not bounds:
                        logger.warning(f"No cached bounds for item {i}. Skipping.")
                        continue

                    cx = (bounds['left'] + bounds['right']) // 2
                    cy = (bounds['top'] + bounds['bottom']) // 2
                    
                    logger.debug(f"Tapping coordinates ({cx}, {cy}) for item {i}")
                    d.click(cx, cy)
                    
                    logger.info("Clicked. Waiting 3s for details...")
                    for _ in range(30): 
                        if not RUNNING: break
                        time.sleep(0.1)
                    if not RUNNING: break
                    
                    # EXTRACT DATA
                    extract_plug_stats(d, name)
                    
                    d.press("back")
                    
                    for _ in range(20): 
                        if not RUNNING: break
                        time.sleep(0.1)
                    
                    visited_stations.add(name)
                    ensure_foreground(d)
                    processed_in_this_view += 1
                    total_visited_count += 1

                except Exception as e:
                    logger.error(f"Error interacting with {name}: {e}")
                    d.press("back") 
                    ensure_foreground(d)
            
            # Check for no new data termination
            if processed_in_this_view == 0:
                consecutive_no_new_data += 1
                logger.warning(f"No new items found in this view. ({consecutive_no_new_data}/{MAX_NO_NEW_DATA})")
            else:
                consecutive_no_new_data = 0
            
            if consecutive_no_new_data >= MAX_NO_NEW_DATA:
                logger.info("No new stations found for 3 consecutive scrolls. Assuming list end.")
                break

            if RUNNING:
                ensure_list_expanded(d)
                slow_scroll_down(d)

    except KeyboardInterrupt:
        logger.info("Stopped by KeyboardInterrupt.")
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
    finally:
        logger.info("Final Stats Report:")
        logger.info(TOTAL_PLUG_STATS)
        if CSV_FILENAME:
            logger.info(f"Data saved to {CSV_FILENAME}")
        logger.info("Cleaning up and exiting...")
        try: sys.exit(0)
        except: os._exit(0)

if __name__ == "__main__":
    main()
