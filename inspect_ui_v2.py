import uiautomator2 as u2
import xml.etree.ElementTree as ET

def inspect():
    d = u2.connect()
    print("Connected. Dumping hierarchy...")
    
    xml_str = d.dump_hierarchy()
    root = ET.fromstring(xml_str)
    
    print("\n--- Searching for Handlebar ---")
    found = False
    for elem in root.iter():
        res_id = elem.attrib.get('resource-id')
        if res_id and "handlebar" in res_id:
            print(f"Found: {res_id} | Class: {elem.attrib.get('class')} | Bounds: {elem.attrib.get('bounds')}")
            found = True
            
    if not found:
        print("Handlebar NOT found in hierarchy.")
        
    print("\n--- All Resource IDs (Sample) ---")
    count = 0
    for elem in root.iter():
        res_id = elem.attrib.get('resource-id')
        if res_id:
            print(res_id)
            count += 1
            if count > 10: break

if __name__ == "__main__":
    inspect()
