import uiautomator2 as u2
from loguru import logger
import time
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime

class AppTraverser:
    def __init__(self, package_name, device_serial=None, max_steps=100):
        self.package_name = package_name
        self.d = u2.connect(device_serial)
        self.max_steps = max_steps
        self.steps_taken = 0
        
        # State tracking
        self.visited_states = set()
        self.state_actions = {} # state_id -> list of available actions
        self.action_cursor = {} # state_id -> index of next action to try
        self.graph_edges = []   # List of {from: id, action: desc, to: id}
        self.state_info = {}    # state_id -> metadata (activity, screenshot path)
        
        # Output setup
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_dir = f"traversal_report_{self.session_id}"
        self.snapshot_dir = os.path.join(self.output_dir, "screenshots")
        
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.snapshot_dir, exist_ok=True)

        # Explicit Stack for DFS Backtracking
        # Each item: {'state_id': str, 'cursor': int, 'actions': list}
        self.dfs_stack = []

    def get_current_activity(self):
        try:
            app_info = self.d.app_current()
            return app_info.get('activity', 'Unknown')
        except:
            return 'Unknown'

    def get_ui_hierarchy(self):
        try:
            return self.d.dump_hierarchy()
        except Exception as e:
            logger.error(f"Failed to dump hierarchy: {e}")
            return ""

    def compute_state_id(self, activity, hierarchy_xml):
        """
        Compute a unique hash for the current UI state.
        Returns (hash, all_text_content)
        """
        all_text = []
        try:
            root = ET.fromstring(hierarchy_xml)
            # Collect interactive elements' signatures
            elements = []
            for node in root.iter():
                # Collect text for analysis
                text = node.attrib.get('text', '')
                if text:
                    all_text.append(text)

                # Check if interactive
                is_clickable = node.attrib.get('clickable') == 'true'
                res_id = node.attrib.get('resource-id', '')
                cls = node.attrib.get('class', '')
                
                if is_clickable or res_id:
                    elements.append(f"{res_id}|{cls}")
            
            elements.sort()
            
            raw_str = f"{activity}::" + ";".join(elements)
            state_hash = hashlib.md5(raw_str.encode('utf-8')).hexdigest()
            return state_hash, all_text
            
        except Exception as e:
            logger.error(f"Error computing state ID: {e}")
            return "error_state", []

    def classify_page(self, text_list):
        text_blob = " ".join(text_list).lower()
        if any(x in text_blob for x in ['login', 'sign in', 'password', 'username']):
            return "Login/Auth"
        if any(x in text_blob for x in ['map', 'navigate', 'location']):
            return "Map/Location"
        if any(x in text_blob for x in ['setting', 'profile', 'account', 'about']):
            return "Settings/Profile"
        return "Unknown"

    def find_actions(self, hierarchy_xml):
        """
        Parse hierarchy to find all clickable elements.
        Returns a list of action dicts: {'type': 'click', 'bounds': [x,y], 'selector': ...}
        """
        actions = []
        try:
            root = ET.fromstring(hierarchy_xml)
            # 1. Find Scrollable Elements
            for node in root.iter():
                # Filter out non-target package elements (e.g. Status Bar, Keyboard, Nav Bar)
                node_pkg = node.attrib.get('package', '')
                
                # Allow System UI Back button (to close keyboard or navigate)
                is_system_back = node_pkg == 'com.android.systemui' and 'back' in node.attrib.get('resource-id', '').lower()
                
                if node_pkg and node_pkg != self.package_name and not is_system_back:
                    continue
                    
                # Add swipe gestures for scrollable containers (even if not marked 'scrollable' but are large lists)
                # Heuristic: If it's a RecyclerView/ListView/ScrollView, add swipe
                cls = node.attrib.get('class', '')
                if any(x in cls for x in ['RecyclerView', 'ListView', 'ScrollView', 'ViewPager']):
                    bounds_str = node.attrib.get('bounds')
                    if bounds_str:
                         actions.append({
                            'type': 'scroll',
                            'desc': f'Scroll {cls}',
                            'bounds': bounds_str,
                            'priority': 1 # Higher priority than clicks
                        })
                    
                if node.attrib.get('scrollable') == 'true':
                    bounds_str = node.attrib.get('bounds')
                    if bounds_str:
                        # Add scroll action
                        actions.append({
                            'type': 'scroll',
                            'desc': 'Scroll Down',
                            'bounds': bounds_str
                        })
            
            # 2. Find Clickable Elements
            # Group similar items (same resource-id) to avoid clicking 100 items in a list
            grouped_items = {} # resource_id -> list of actions
            
            for node in root.iter():
                # Filter out non-target package elements
                node_pkg = node.attrib.get('package', '')
                
                # Allow System UI Back button
                is_system_back = node_pkg == 'com.android.systemui' and 'back' in node.attrib.get('resource-id', '').lower()
                
                if node_pkg and node_pkg != self.package_name and not is_system_back:
                    continue

                # Ignore EditText/text input fields (including children of TextInputLayout)
                cls = node.attrib.get('class', '')
                if 'EditText' in cls:
                    continue

                # Ignore WebViews (often cause traps) unless necessary
                # if 'WebView' in cls:
                #    continue

                if node.attrib.get('clickable') == 'true':
                    bounds_str = node.attrib.get('bounds')
                    res_id = node.attrib.get('resource-id', '')
                    cls = node.attrib.get('class', '')
                    content_desc = node.attrib.get('content-desc', '')
                    text = node.attrib.get('text', '')[:20] # truncate
                    
                    # BLACKLIST: Logout/Sign out keywords
                     full_label = (text + " " + content_desc + " " + res_id).lower()
                     if any(x in full_label for x in ['logout', 'sign out', 'cerrar sesión', 'cerrar sesion', 'salir', '登出', '退出', 'eliminar', 'delete', 'remove']):
                         continue
 
                     if bounds_str:
                        # Parse bounds "[x1,y1][x2,y2]"
                        import re
                        coords = re.findall(r'\d+', bounds_str)
                        if len(coords) == 4:
                            x1, y1, x2, y2 = map(int, coords)
                            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                            
                            # Use content-desc or text for description if res_id is missing
                            label = text if text else content_desc
                            if not label: label = "Unknown"

                            action = {
                                'type': 'click',
                                'x': cx,
                                'y': cy,
                                'desc': f"Click {label} ({res_id}|{cls})",
                                'bounds': bounds_str,
                                'res_id': res_id,
                                'cls': cls,
                                'priority': 2 # Default priority
                            }
                            
                            # Grouping Logic:
                            # Use text/desc in key to separate distinct buttons that lack resource-id
                            group_key = res_id if res_id else f"{cls}_{label}"
                            
                            if group_key not in grouped_items:
                                grouped_items[group_key] = []
                            grouped_items[group_key].append(action)

            # Process groups:
            for key, group in grouped_items.items():
                if len(group) > 1:
                    if len(group) > 5:
                         actions.extend(group[:3])
                    else:
                         actions.extend(group)
                else:
                    actions.extend(group)
            
            # Sort actions by priority (Lower number = Higher priority)
            # Priority Scheme:
            # 0: Tabs/Bottom Navigation (Main Sections)
            # 1: Generic Content Clicks (Drill Down)
            # 2: Scroll (Reveal more)
            # 3: UI Back / Close (Return - do this last)
            
            for a in actions:
                desc = a['desc'].lower()
                
                # High Priority: Navigation Tabs/Bottom Bar
                if any(x in desc for x in ['soporte', 'historial', 'cuenta', 'cargadores', 'home', 'inicio', 'tab', 'nav']):
                     a['priority'] = 0
                elif a.get('y', 0) > 2100: # Very bottom of screen
                     a['priority'] = 0
                
                # Low Priority: UI Back / Close
                elif any(x in desc for x in ['back', 'atrás', 'volver', 'close', 'cerrar', 'navigate up', 'up', '..', '×', 'cancel']):
                     a['priority'] = 3
                
                # Scroll priority
                elif a['type'] == 'scroll':
                     a['priority'] = 2 
            
            actions.sort(key=lambda x: x['priority'])
                    
        except Exception as e:
            logger.error(f"Error finding actions: {e}")
        return actions

    def save_screenshot(self, state_id):
        filename = f"state_{state_id}.jpg"
        path = os.path.join(self.snapshot_dir, filename)
        try:
            self.d.screenshot(path)
            return path
        except:
            return None

    def run(self):
        logger.info(f"Starting traversal for {self.package_name}")
        
        # Ensure app is running
        self.d.app_start(self.package_name, stop=True)
        time.sleep(5)
        
        # Handle initial popups (Permissions)
        # Simple watcher setup
        self.d.watcher("PERMISSIONS").when("ALLOW").click()
        self.d.watcher("PERMISSIONS_2").when("Allow").click()
        self.d.watcher("WHILE_USING").when("While using the app").click()
        self.d.watcher.start()
        
        while self.steps_taken < self.max_steps:
            self.steps_taken += 1
            
            # 1. Analyze Current State
            activity = self.get_current_activity()
            xml = self.get_ui_hierarchy()
            state_id, page_text = self.compute_state_id(activity, xml)
            
            logger.info(f"Step {self.steps_taken}: State {state_id} ({activity})")
            
            # 2. Record New State
            if state_id not in self.visited_states:
                logger.info(f"New state discovered: {state_id}")
                self.visited_states.add(state_id)
                self.save_screenshot(state_id)
                
                actions = self.find_actions(xml)
                self.state_actions[state_id] = actions
                self.action_cursor[state_id] = 0
                
                page_type = self.classify_page(page_text)
                self.state_info[state_id] = {
                    "activity": activity,
                    "type": page_type,
                    "text_content": page_text[:50],
                    "first_seen_step": self.steps_taken
                }
            
            # 3. Update DFS Stack
            # If we moved to a new state (or just started), push it to stack
            if not self.dfs_stack or self.dfs_stack[-1] != state_id:
                # Check if we are in a loop (state already in stack)
                if state_id in self.dfs_stack:
                    logger.warning(f"Detected loop to state {state_id}. We might be going in circles.")
                    # If we are looping, maybe we shouldn't add it again? 
                    # But we are physically there. We should process it.
                    # Standard DFS avoids visiting visited nodes.
                    # If state is visited AND we have no actions left, we will backtrack.
                    # If we have actions, we continue.
                    pass
                
                self.dfs_stack.append(state_id)
                logger.info(f"Stack Depth: {len(self.dfs_stack)}. Pushed {state_id}")

            # 4. Decide Next Action
            actions = self.state_actions.get(state_id, [])
            cursor = self.action_cursor.get(state_id, 0)
            
            if cursor < len(actions):
                # Execute next available action
                action = actions[cursor]
                self.action_cursor[state_id] += 1
                
                logger.info(f"Executing action {cursor + 1}/{len(actions)}: {action['desc']}")
                
                try:
                    if action['type'] == 'click':
                        self.d.click(action['x'], action['y'])
                    elif action['type'] == 'scroll':
                        # Parse bounds to find center and swipe up
                        import re
                        coords = re.findall(r'\d+', action['bounds'])
                        if len(coords) == 4:
                            x1, y1, x2, y2 = map(int, coords)
                            cx = (x1 + x2) // 2
                            # Swipe from bottom 3/4 to top 1/4 of the element
                            sy = y1 + (y2 - y1) * 0.75
                            ey = y1 + (y2 - y1) * 0.25
                            self.d.swipe(cx, sy, cx, ey, duration=0.5)
                    
                    time.sleep(2) # Wait for animation
                    
                    # Record transition (Edge)
                    next_activity = self.get_current_activity()
                    next_xml = self.get_ui_hierarchy()
                    next_state_id, _ = self.compute_state_id(next_activity, next_xml)
                    
                    self.graph_edges.append({
                        "from": state_id,
                        "action": action['desc'],
                        "to": next_state_id
                    })
                    
                except Exception as e:
                    logger.error(f"Action failed: {e}")
                    
            else:
                # No more actions in this state.
                logger.info(f"State {state_id} exhausted.")
                
                # Pop current state (we are done with it)
                if self.dfs_stack:
                    popped = self.dfs_stack.pop()
                    logger.info(f"Popped {popped} from stack.")
                
                if not self.dfs_stack:
                    logger.success("DFS Stack empty. Traversal finished.")
                    break
                    
                # User requested NOT to use physical BACK button.
                # If we are here, it means we have clicked all available elements in this state.
                # Including any "UI Back" buttons (which were Priority 3).
                # If we are still in this state after clicking "UI Back", then the UI Back didn't work or doesn't exist.
                
                logger.warning("State exhausted and physical BACK is disabled. We might be stuck if no UI navigation moved us away.")
                # We loop again. If we are truly stuck in the same state, the next iteration will find 0 actions (cursor at end)
                # and we will come back here.
                # To prevent infinite loop of "Exhausted -> Pop -> Loop -> Exhausted", we need to check if we moved.
                
                # If we pop the stack, the next iteration will see `dfs_stack` has changed.
                # But `state_id` might be the same.
                # If `state_id` is same as popped state, we are physically stuck.
                # We should probably stop or restart.
                
                # Check if we are stuck
                current_activity = self.get_current_activity()
                current_xml = self.get_ui_hierarchy()
                current_state_id, _ = self.compute_state_id(current_activity, current_xml)
                
                if current_state_id == state_id:
                     logger.error("STUCK: We are in an exhausted state and cannot move back. Terminating session.")
                     break
                else:
                     logger.info("It seems we moved to a different state via UI action. Continuing.")
                
        self.save_report()
        self.d.watcher.stop()

    def save_report(self):
        report = {
            "package": self.package_name,
            "states": self.state_info,
            "transitions": self.graph_edges,
            "stats": {
                "total_steps": self.steps_taken,
                "unique_states": len(self.visited_states)
            }
        }
        
        report_path = os.path.join(self.output_dir, "structure_analysis.json")
        with open(report_path, "w", encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        
        logger.success(f"Traversal complete. Report saved to {report_path}")

if __name__ == "__main__":
    import argparse
    
    # Simple CLI
    target_package = "com.enerlink.evx.cityenergy" 
    if len(sys.argv) > 1:
        target_package = sys.argv[1]
        
    traverser = AppTraverser(target_package)
    try:
        traverser.run()
    except KeyboardInterrupt:
        traverser.save_report()
        logger.info("Interrupted by user.")
