import uiautomator2 as u2

def check_handlebar():
    d = u2.connect()
    print(f"Connected: {d.serial}")
    
    handlebar_id = "com.xatori.Plugshare:id/handlebar"
    
    elem = d(resourceId=handlebar_id)
    if elem.exists:
        info = elem.info
        print(f"Handlebar found!")
        print(f"Bounds: {info['bounds']}")
        # Center Y
        bounds = info['bounds']
        cy = (bounds['top'] + bounds['bottom']) / 2
        print(f"Center Y: {cy}")
        
        # Screen height
        h = d.window_size()[1]
        print(f"Screen Height: {h}")
        print(f"Ratio: {cy/h:.2f}")
    else:
        print("Handlebar NOT found.")

if __name__ == "__main__":
    check_handlebar()
