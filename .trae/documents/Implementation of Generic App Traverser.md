# Automated App Traversal & Analysis Tool

I have created a new standalone tool `generic_traverser.py` to handle the requirements. This tool is designed to be generic and can traverse any app, defaulting to `com.enerlink.evx.cityenergy`.

## Implementation Details

### 1. `AppTraverser` Class ([generic_traverser.py](file:///c:\Code\PlugShareAuto\generic_traverser.py))
- **State Identification**: Uses a combination of the current **Activity Name** and a **Structural Hash** of all interactive elements (buttons, inputs, lists) to uniquely identify a "page". This ensures that even if the content changes slightly, the structure is recognized.
- **Traversal Strategy**: Implements a **Depth-First Search (DFS)** approach.
    - It explores a state, finds all clickable actions, and executes them one by one.
    - It keeps track of visited states to avoid cycles.
    - It automatically presses **BACK** when all actions in a state are exhausted to backtrack.
- **Functional Analysis**:
    - **Text Extraction**: Captures all visible text on each screen.
    - **Page Classification**: Uses heuristics (keywords like "Login", "Map", "Settings") to guess the type of the current page.
- **Reporting**:
    - Saves a **JSON Graph** (`structure_analysis.json`) mapping all transitions (State A -> Action -> State B).
    - Captures **Screenshots** of every unique state discovered.

### 2. Usage
You can run the tool directly from the terminal:

```bash
python generic_traverser.py
```
*It defaults to `com.enerlink.evx.cityenergy`.*

Or specify a different package:
```bash
python generic_traverser.py com.example.app
```

### 3. Output
The tool creates a timestamped folder (e.g., `traversal_report_2024...`) containing:
- `screenshots/`: Visual log of all visited pages.
- `structure_analysis.json`: Detailed data structure of the app's navigation flow and page content.

### 4. Next Steps
- Connect your device.
- Run the script.
- Check the generated report to see the structure of the target app.
