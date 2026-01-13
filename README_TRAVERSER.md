# Generic App Traverser & Analyzer

This tool is designed to traverse any Android application automatically, mapping its structure and capturing screenshots of every state.

## Features
- **Automated Traversal**: Uses DFS (Depth-First Search) to explore clickable elements.
- **State Identification**: Distinguishes pages based on UI structure (Activity + Interactive Elements).
- **Functional Analysis**: Extracts text to guess page types (Login, Map, Settings, etc.).
- **Reporting**: Generates a JSON report with the transition graph and a folder of screenshots.

## Usage

1. Connect your Android device via ADB.
2. Run the script:

```bash
python generic_traverser.py [package_name]
```

Default package is `com.enerlink.evx.cityenergy`.

```bash
python generic_traverser.py
```

## Output
The script creates a directory `traversal_report_YYYYMMDD_HHMMSS/` containing:
- `structure_analysis.json`: The graph of states and transitions.
- `screenshots/`: Screenshots of every visited state.

## Configuration
You can adjust `max_steps` in the `AppTraverser` class init to limit the run duration.
