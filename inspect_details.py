import uiautomator2 as u2
import time
import xml.etree.ElementTree as ET

def inspect_details():
    d = u2.connect()
    print(f"Connected: {d.serial}")
    
    # Check if we are on list or details
    # List has handlebar, details usually doesn't or has specific details elements
    if d(resourceId="com.xatori.Plugshare:id/handlebar").exists:
        print("On List Page. Clicking first item to go to details...")
        try:
            d(resourceId="com.xatori.Plugshare:id/name_textview", instance=0).click()
            time.sleep(3)
        except Exception as e:
            print(f"Failed to click item: {e}")
            return

    print("Dumping hierarchy of Details Page...")
    xml_str = d.dump_hierarchy()
    root = ET.fromstring(xml_str)
    
    print("\n--- Potential Plug Info ---")
    # Look for text containing plug names or counts
    # Common plug types: J1772, CCS, CHAdeMO, Tesla, NACS, Type 2, Wall
    keywords = ["J-1772", "CCS", "CHAdeMO", "Tesla", "NACS", "Type 2", "Wall", "kW", "个插头", "Available", "Busy"]
    
    for elem in root.iter():
        text = elem.attrib.get('text', '')
        desc = elem.attrib.get('content-desc', '')
        res_id = elem.attrib.get('resource-id', '')
        
        content = text or desc
        if content:
            # Check keywords
            if any(k.lower() in content.lower() for k in keywords):
                print(f"Match: '{content}' | ID: {res_id} | Class: {elem.attrib.get('class')}")
                
            # Also just print elements with ids related to connectors/plugs
            if "connector" in res_id or "plug" in res_id:
                print(f"ID Match: '{content}' | ID: {res_id}")

    print("\n--- All Text (First 30) ---")
    count = 0
    for elem in root.iter():
        text = elem.attrib.get('text')
        if text and len(text) > 1:
            print(f"Text: {text} | ID: {elem.attrib.get('resource-id')}")
            count += 1
            if count > 30: break

if __name__ == "__main__":
    inspect_details()
