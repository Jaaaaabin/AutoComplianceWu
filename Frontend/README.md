# 🧱 IFCVisuer — Project Overview

This repository contains multiple implementations for visualizing IFC models in the browser.  
The **active implementation** is located in the `core/` folder.

---

## 📁 Project Structure

```
/

├── data/                      # Static assets (e.g., icons, logos, base files)
├── core/                           # ✅ Active IFC viewer (Vite + JS + Python tools)
│   ├── node_modules/               # Local dependencies (auto-generated)
│   ├── index.html                  # Main entry point for the IFC viewer web app
│   ├── package.json                # Project metadata and NPM scripts
│   ├── package-lock.json           # Dependency lock file (exact versions)
│   ├── README.md                   # Setup and usage instructions for this module
│   ├── style.css                   # Global stylesheet
│   └── ThatOpenCompanyLoader.js    # Main JS module responsible for loading the viewer
│
└── README.md                       # Project-level overview (this file)
```

---

# ThatOpenCompany IFC Viewer

This module provides a lightweight IFC model viewer built with **[Vite](https://vitejs.dev/)**, **[Three.js](https://threejs.org/)**, and custom components from the `ThatOpenCompany` library.

---

## 🚀 Setup Instructions

### 1. Install Dependencies

Install all required packages by running:

```bash
npm install
```

### 2. Start the Development Server


To launch the viewer on port `3000`, first direct to the core folder:

```bash
cd core
```

Then run:

```bash
npx vite --port 3000
```

Once the server is running, open your browser and visit:

```
http://localhost:3000
```

---

## 📦 Notes

- All files in `data/` are accessible to the frontend and can be used for storing IFC files, viewer configuration, or generated JSON data.
- It is designed for fast loading, modular customization, and integration with backend tools such as `ifcopenshell`.

---

## 📄 License

MIT License — free to use, modify, and distribute with attribution.