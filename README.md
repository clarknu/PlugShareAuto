# Android Automation Tool

This tool connects to an Android device via USB and performs automation tasks, starting with launching a specified application.

## Prerequisites

1.  **Python 3**: Ensure Python is installed.
2.  **Android Device**:
    *   Enable **Developer Options** (Tap Build Number 7 times in Settings > About Phone).
    *   Enable **USB Debugging** in Developer Options.
    *   Connect the device to your PC via USB.

## Installation

Install the required dependencies:

```bash
pip install -r requirements.txt
```

## Usage

### Method 1: USB Connection (Recommended for first run)

1.  Connect your Android phone via USB.
2.  Run the main script:

```bash
python main.py
```

### Method 2: WiFi Connection

To connect wirelessly, you need to enable ADB over TCP/IP first.

1.  Connect your phone via USB.
2.  Open a terminal and run:
    ```bash
    adb tcpip 5555
    ```
3.  Disconnect the USB cable.
4.  Find your phone's IP address (Settings > About Phone > Status > IP Address).
5.  Edit `main.py` and set `device_target` to your IP:
    ```python
    device_target = "192.168.1.5"  # Replace with your phone's IP
    ```
6.  Run the script:
    ```bash
    python main.py
    ```

### First Run Note

**First Run**: The tool (via `uiautomator2`) may install a helper service (`com.github.uiautomator`) on your phone. Please **allow/accept** any installation prompts on your phone screen.

## Configuration

To change the target application, edit `main.py` and update the `package_name` variable:

```python
package_name = "com.your.app.package"
```

## Troubleshooting

*   **No device found**: Make sure USB debugging is on and the cable is good. Run `adb devices` in a terminal to check.
*   **Connection refused**: Check if you need to authorize the computer on your phone screen (RSA Key prompt).
