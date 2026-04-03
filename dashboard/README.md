# Design Alteration Selector for Code Compliance

Interactive dashboard for evaluating and selecting design alterations.

## Setup

```bash
cd dashboard
npm install
npm run dev
```

Opens at `http://localhost:5173`.

## Loading data

Click **LOAD JSON** in the bottom bar and select your `results_summary.json` file
(produced by `tempo_eva.py collect()`).

## Project structure

```
dashboard/
├── index.html              ← entry HTML
├── package.json
├── vite.config.js
├── public/
│   └── icons/              ← SVG icons (action + component types)
│       ├── CREATE.svg
│       ├── MODIFY.svg
│       ├── SWAP.svg
│       ├── DELETE.svg
│       ├── WALL.svg
│       ├── DOOR.svg
│       ├── COLUMN.svg
│       ├── WINDOW.svg
│       ├── SLAB.svg
│       ├── STAIR.svg
│       └── RAMP.svg
└── src/
    ├── main.jsx            ← React entry point
    ├── App.jsx             ← Main app (General, Performance, Combination tabs)
    ├── DecisionTab.jsx     ← Decision tab (interactive issue resolver)
    ├── Icons.jsx           ← Inline SVG icon components + placeholder logic
    ├── analytics.js        ← computeAnalytics, PARAMS, helpers
    ├── theme.js            ← Color/theme constants
    └── sampleData.js       ← Default embedded data (for dev)
```

## Tabs

- **General** — Summary metrics + solutions-per-issue bar chart (colored by key prefix)
- **Performance** — Shared solutions table with expandable issue details + action/component icons
- **Combination** — Unique vs shared stacked bar + overlap heatmap
- **Decision** — Interactive issue resolver: pick solutions, auto-cover related issues
