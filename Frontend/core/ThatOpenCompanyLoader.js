// ======== Import Dependencies ========
// Importing BIM UI components, IFC handling libraries, and Three.js
import * as BUI from "@thatopen/ui";
import * as WEBIFC from "web-ifc";
import * as OBC from "@thatopen/components";
import * as OBCF from "@thatopen/components-front";
import * as THREE from "three";

// ======== Global State Variables ========
let viewerCount = 1;        // viewerCount: Keeps track of how many viewer containers are in use
let guidMapByFile = {};     // guidMapByFile: Maps file names to their associated GUIDs for highlighting
const viewerData = [];      // viewerData: Holds references to the viewer setups
let syncCamera = false;     // syncCamera: Global flag for enabling/disabling camera synchronization
const activeFloors = new Set();
const activeCategories = new Set();

// ======== UI Button Event Listeners ========
// Toggles camera synchronization between viewers.
document.getElementById("sync-cam-btn").addEventListener("click", () => {
  syncCamera = !syncCamera;
  document.getElementById("sync-cam-btn").classList.toggle("active");
});

// Adds a new viewer container with its own camera and scene.
document.getElementById("add-viewer-btn").addEventListener("click", async () => {
  viewerCount++;
  const id = `viewerContainer${viewerCount}`;

  const container = document.createElement("div");
  container.id = id;
  container.classList.add("viewer-container");
  document.getElementById("viewer-wrapper").appendChild(container);

  const config = { id, lookAt: [12, 6, 8, 0, 0, -10] };
  const data = await setupViewer(config);
  viewerData.push(data);
});

// Removes the most recently added viewer container.
document.getElementById("remove-viewer-btn").addEventListener("click", () => {
  if (viewerCount === 1) return;

  const containerId = `viewerContainer${viewerCount}`;
  const container = document.getElementById(containerId);
  if (container) container.remove();

  viewerData.pop();
  viewerCount--;
});

// Opens file picker for uploading multiple IFC files and assigns each one to a separate viewer.
document.getElementById("bulk-upload-btn").addEventListener("click", () => {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".ifc, .txt";
  input.multiple = true;

  input.addEventListener("change", async (event) => {
    const files = Array.from(event.target.files);
    for (let i = 0; i < files.length; i++) {
      const file = files[i];

      // If more viewers are needed
      if (viewerCount < i + 1) {
        viewerCount++;
        const newId = `viewerContainer${viewerCount}`;
        const newContainer = document.createElement("div");
        newContainer.id = newId;
        newContainer.classList.add("viewer-container");
        document.getElementById("viewer-wrapper").appendChild(newContainer);

        const newData = await setupViewer({ id: newId, lookAt: [12, 6, 8, 0, 0, -10] });
        viewerData.push(newData);
      }

      await loadMultiIFCIntoViewer(files[i], viewerData[i]);
    }
  });

  input.click();
});

// ======== Viewer Setup Function ========
// Initializes a new viewer (canvas, scene, camera, renderer, etc.) with BIM components.
async function setupViewer(config) {
  const container = document.getElementById(config.id);
  if (!container) throw new Error(`Container ${config.id} not found!`);

  const components = new OBC.Components();

  await components.init();

  const classifier = components.get(OBC.Classifier);
  const hider = components.get(OBC.Hider);
  const indexer = components.get(OBC.IfcRelationsIndexer);
  const fragments = components.get(OBC.FragmentsManager);
  const worlds = components.get(OBC.Worlds);

  const world = worlds.create();
  world.scene = new OBC.SimpleScene(components);
  world.renderer = new OBC.SimpleRenderer(components, container);
  world.camera = new OBC.SimpleCamera(components);

  world.camera.controls.setLookAt(...config.lookAt);
  world.scene.setup();

  world.renderer.three.setClearColor(0x000000, 0);
  container.style.backgroundColor = "transparent";

  monitorCamera(world);

  // createLoadIfcButton(container, viewer);
  
  return { world, container, fragments, classifier, hider, indexer };
}

// ======== IFC Loader for Bulk Uploads ========
// Loads multiple IFC files into the viewer.
async function loadMultiIFCIntoViewer(file, viewer) {
  const { container, world, fragments, classifier, indexer, hider } = viewer;
  const components = world.components;

  try {
    // --- Step 1: Load IFC file into buffer ---
    const arrayBuffer = await file.arrayBuffer();
    const buffer = new Uint8Array(arrayBuffer);

    const loader = components.get(OBC.IfcLoader);
    await loader.setup();
    const model = await loader.load(buffer, { useJSON: true });
    if (!model) throw new Error("Model is undefined.");
    model.name = file.name;

    // --- Step 2: Add model name label to UI ---
    let nameLabel = container.querySelector(".ifc-name-label");
    if (!nameLabel) {
      nameLabel = document.createElement("div");
      nameLabel.className = "ifc-name-label";
      container.appendChild(nameLabel);
    }
    nameLabel.textContent = file.name;

    // --- Step 3: Add model to scene and wait one frame ---
    world.scene.three.add(model);
    await new Promise(resolve => requestAnimationFrame(resolve));

    // --- Step 4: Flatten color-guid map into a list of all valid GUIDs ---
    const fileKey = file.name.split(".")[0];
    const colorMap = guidMapByFile[fileKey];

    if (colorMap && typeof colorMap === "object") {
      console.log(`Color-GUID map for ${file.name}:`, colorMap);
      await highlightGUIDs(components, world, colorMap, file.name);
    } else {
      console.warn(`No highlight data found for fileKey: ${fileKey}`);
    }

    // --- Step 5: Classify entities and spatial structures ---
    classifier.byEntity(model);
    await indexer.process(model);

    try {
      await classifier.bySpatialStructure(model, {
        isolate: new Set([WEBIFC.IFCBUILDINGSTOREY]),
      });
    } catch (e) {
      console.warn("Spatial classification skipped:", e.message);
    }

    // --- Step 6: Organize floors into classifier list ---
    if (!classifier.list.spatialStructures) classifier.list.spatialStructures = {};
    const storeys = classifier.find({ entities: ["IFCBUILDINGSTOREY"] });
    if (storeys?.length) {
      for (const storey of storeys) {
        classifier.list.spatialStructures[storey.name || `Storey ${storey.id}`] = storey;
      }
    }

    // --- Step 7: Initialize viewer-specific UI ---
    createViewerMenu({ model, container, classifier, hider, indexer });
    createGlobalCategoryMenu();

  } catch (e) {
    console.error("Bulk model load failed:", e);
    alert("Model could not be loaded: " + e.message);
  }
}

// ======== Camera Synchronization Monitor ========
// Continuously monitors camera movement in one viewer and updates others when sync is enabled
function monitorCamera(world) {
  let lastPos = null;
  let lastTarget = null;
  const controls = world.camera.controls;

  function checkCameraSync() {
    if (!syncCamera) {
      requestAnimationFrame(checkCameraSync);
      return;
    }

    const currentPos = controls.getPosition();
    const currentTarget = controls.getTarget();

    const changed =
      !lastPos || !lastTarget ||
      currentPos.distanceTo(lastPos) > 0.01 ||
      currentTarget.distanceTo(lastTarget) > 0.01;

    if (changed) {
      lastPos = currentPos.clone();
      lastTarget = currentTarget.clone();

      for (const data of viewerData) {
        if (data.world !== world) {
          data.world.camera.controls.setLookAt(
            currentPos.x, currentPos.y, currentPos.z,
            currentTarget.x, currentTarget.y, currentTarget.z,
            true
          );
        }
      }
    }

    requestAnimationFrame(checkCameraSync);
    
  }
  requestAnimationFrame(checkCameraSync);
}

// ======== Per-Viewer UI Panel Menu (Floors + Categories) ========
// Builds a floating menu panel for toggling floor visibility and category visibility
function createViewerMenu({ model, container, classifier, hider, indexer }) {
  const panel = BUI.Component.create(() => {
    return BUI.html`
      <bim-panel active label="Viewer Controls" class="options-menu floating-panel">
        <bim-panel-section collapsed label="Floors" name="Floors"></bim-panel-section>
        <bim-panel-section collapsed label="Categories" name="Categories"></bim-panel-section>
      </bim-panel>
    `;
  });

  container.appendChild(panel);

  const floorSection = panel.querySelector("bim-panel-section[name='Floors']");
  const categorySection = panel.querySelector("bim-panel-section[name='Categories']");

  const spatialStructures = classifier.list.spatialStructures;
  const storeyNames = Object.keys(spatialStructures);
  
  // by storeyNames
  for (const name of storeyNames) {
    const checkbox = BUI.Component.create(() => {
      return BUI.html`
        <bim-checkbox checked label="${name}"
          @change="${({ target }) => {
            if (target.checked) activeFloors.add(name);
            else activeFloors.delete(name);
            updateVisibility({ model, classifier, hider, indexer });
          }}">
        </bim-checkbox>
      `;
    });
    floorSection.append(checkbox);
  }

  const classNames = Object.keys(classifier.list.entities || {});

  // by classNames
  for (const name of classNames) {
    const checkbox = BUI.Component.create(() => {
      return BUI.html`
        <bim-checkbox checked label="${name}"
          @change="${({ target }) => {
            if (target.checked) activeCategories.add(name);
            else activeCategories.delete(name);
            updateVisibility({ model, classifier, hider, indexer });
          }}">
        </bim-checkbox>
      `;
    });
    categorySection.append(checkbox);
  }
  const button = document.createElement("button");
  button.className = "viewer-settings-btn";
  button.innerHTML = `<span class="material-symbols-outlined">settings</span>`;
  button.addEventListener("click", () => {
    panel.classList.toggle("options-menu-visible");
  });
  container.appendChild(button);
}

// ========  ========
function updateVisibility({ model, classifier, hider, indexer }) {
  if (!model || !classifier || !hider || !indexer) {
    console.warn("❗ Missing required components for updateVisibility");
    return;
  }

  const activeFloors = new Set();
  const activeCategories = new Set();

  // Collect currently checked floor and category checkboxes
  document.querySelectorAll("bim-checkbox[label]").forEach((checkbox) => {
    const label = checkbox.getAttribute("label");
    const isChecked = checkbox.hasAttribute("checked");

    const isFloor = classifier.list.spatialStructures?.hasOwnProperty(label);
    const isCategory = classifier.list.entities?.hasOwnProperty(label);

    if (isChecked) {
      if (isFloor) activeFloors.add(label);
      if (isCategory) activeCategories.add(label);
    }
  });

  const floorCategoryIDs = new Set();

  // If either set is empty, hide everything
  if (activeFloors.size === 0 || activeCategories.size === 0) {
    hider.clear();
    console.log("🚫 No active floor or category selections. All hidden.");
    return;
  }

  // Loop through all selected floors
  for (const floorName of activeFloors) {
    const floor = classifier.list.spatialStructures[floorName];
    if (!floor || floor.id == null) continue;

    const floorChildren = indexer.getEntityChildren(model, floor.id);

    // For each floor, filter only category items
    for (const categoryName of activeCategories) {
      const categoryElements = classifier.find({ entities: [categoryName] }) || [];

      for (const elem of categoryElements) {
        if (floorChildren.includes(elem.id)) {
          floorCategoryIDs.add(elem.id);
        }
      }
    }
  }

  console.log(`✅ Showing ${floorCategoryIDs.size} elements in intersection of selected floors and categories.`);

  const fragMap = model.getFragmentMap(Array.from(floorCategoryIDs));
  hider.clear();
  hider.set("filtered-result", fragMap);
}

// ========  ========
function updateCheckboxStates(intersectionIDs, model, classifier, indexer) {
  // For floor checkboxes
  for (const name of Object.keys(classifier.list.spatialStructures)) {
    const floor = classifier.list.spatialStructures[name];
    const checkbox = document.querySelector(`bim-checkbox[label="${name}"]`);
    const input = checkbox?.shadowRoot?.querySelector("input[type='checkbox']");
    if (!input || !floor?.id) continue;

    const children = indexer.getEntityChildren(model, floor.id);
    const matchCount = children.filter(id => intersectionIDs.has(id)).length;

    input.indeterminate = matchCount > 0 && matchCount < children.length;
    input.checked = matchCount === children.length;
  }

  // For category checkboxes
  for (const name of Object.keys(classifier.list.entities || {})) {
    const checkbox = document.querySelector(`bim-checkbox[label="${name}"]`);
    const input = checkbox?.shadowRoot?.querySelector("input[type='checkbox']");
    if (!input) continue;

    const found = classifier.find({ entities: [name] });
    const matchCount = found.filter(el => intersectionIDs.has(el.id)).length;

    input.indeterminate = matchCount > 0 && matchCount < found.length;
    input.checked = matchCount === found.length;
  }
}

// ======== Global Menu for All Viewers (Shared Floor & Category Toggles) ========
// Creates a shared menu outside the viewer containers that applies toggling globally
function createGlobalCategoryMenu() {
  const container = document.getElementById("global-categories");
  if (!container) return;

  container.innerHTML = "";

  const floorPanel = document.createElement("div");
  floorPanel.innerHTML = `<strong>Floors</strong>`;
  container.appendChild(floorPanel);

  const allFloors = new Set();
  viewerData.forEach(data => {
    const spatial = data.classifier.list.spatialStructures || {};
    for (const name in spatial) {
      allFloors.add(name);
    }
  });

  for (const name of allFloors) {
    const checkbox = BUI.Component.create(() => {
      return BUI.html`
        <bim-checkbox checked label="${name}"
          @change="${({ target }) => {
          viewerData.forEach(data => {
            const storey = data.classifier.list.spatialStructures[name];
            const model = data.fragments.groups.values().next().value;
            if (!storey || storey.id == null || !model) return;
            const childrenIDs = data.indexer.getEntityChildren(model, storey.id);
            const fragMap = model.getFragmentMap(childrenIDs);
            data.hider.set(target.value, fragMap);
          });
        }}">
        </bim-checkbox>
      `;
    });
    floorPanel.appendChild(checkbox);
  }

  const categoryPanel = document.createElement("div");
  categoryPanel.innerHTML = `<br><strong>Categories</strong>`;
  container.appendChild(categoryPanel);

  const allCategories = new Set();
  viewerData.forEach(data => {
    const entities = data.classifier.list.entities || {};
    for (const name in entities) {
      allCategories.add(name);
    }
  });

  for (const name of allCategories) {
    const checkbox = BUI.Component.create(() => {
      return BUI.html`
        <bim-checkbox checked label="${name}"
          @change="${({ target }) => {
          viewerData.forEach(data => {
            const found = data.classifier.find({ entities: [name] });
            if (found) data.hider.set(target.value, found);
          });
        }}">
        </bim-checkbox>
      `;
    });
    categoryPanel.appendChild(checkbox);
  }
}

// ======== First Viewer Auto-Setup on Load ========
// Only setup viewer if it's not already initialized
if (viewerData.length === 0) {
  setupViewer({ id: "viewerContainer1", lookAt: [12, 6, 8, 0, 0, -10] }).then(data => {
    viewerData.push(data);
  });
}

// ======== Load External GUID Map JSON File ========
// Used for highlighting specific components in IFC models based on external mapping
fetch("./res/map_visualization.json")
  .then(res => res.json())
  .then(data => {
    guidMapByFile = data;
    console.log("GUID JSON uploaded:", guidMapByFile);
  })
  .catch(err => {
    console.error("GUID JSON couldn't be uploaded:", err);
  });

// ======== Highlight Elements by GUIDs with Color Groups ========
async function highlightGUIDs(components, world, colorGuidMap, fileName) {
  const fileKey = fileName?.split(".")[0] || "model";

  if (!colorGuidMap || typeof colorGuidMap !== "object") {
    console.warn("⚠️ Invalid or missing colorGuidMap");
    return;
  }

  const fragmentsManager = components.get(OBC.FragmentsManager);
  const model = fragmentsManager.groups.values().next().value;
  if (!model) {
    console.warn("❌ No model found.");
    return;
  }

  const fragmentMap = model.getFragmentMap();
  const highlighter = components.get(OBCF.Highlighter);
  await highlighter.setup({ world });

  for (const [color, guidList] of Object.entries(colorGuidMap)) {
    if (!Array.isArray(guidList)) continue;
    console.log(`🎨 Processing color group: ${color}`);
    console.log("📌 GUIDs:", guidList);

    const selection = {};

    for (const [fragmentID, expressIDs] of Object.entries(fragmentMap)) {
      for (const expressID of expressIDs) {
        let props;
        try {
          props = await model.getProperties(Number(expressID));
        } catch {
          continue;
        }

        const guid = props?.GlobalId?.value || props?.GlobalId;
        if (guidList.includes(guid)) {
          if (!selection[fragmentID]) selection[fragmentID] = new Set();
          selection[fragmentID].add(Number(expressID));
        }
      }
    }

    if (Object.keys(selection).length > 0) {
      
      try {
        const name = `highlight-${fileKey}-${color}`;
        const highlightColor = new THREE.Color(color); 

        // add a color for highlight.
        try {
          highlighter.add(name, highlightColor);
        } catch (err) {
          console.warn(`🟡 Style "${name}" already exists, skipping add`);
        }

        const count = Object.values(selection).reduce((acc, set) => acc + set.size, 0);
        console.log(`🚀 Highlighting ${count} items with color ${color}`);
        const printableSelection = {};
        for (const [fragID, idSet] of Object.entries(selection)) {
          printableSelection[fragID] = Array.from(idSet);
        }
        console.log("-> Selection:", printableSelection);

        await highlighter.highlightByID(name, selection, false, false);
      } catch (err) {
        console.warn(`❗ highlightByID failed for color ${color}:`, err.message);
      }
    } else {
      console.log(`ℹ️ No matches found for color ${color}`);
    }
  }
}

// ======== Global Transparency Slider Logic ========
document.getElementById("global-opacity-slider").addEventListener("input", (event) => {
  const value = parseInt(event.target.value, 10);
  const opacity = 1 - value / 100;

  console.log(`🔧 Global transparency adjusted to ${value}% (opacity = ${opacity})`);

  viewerData.forEach(({ fragments }) => {
    for (const group of fragments.groups.values()) {
      for (const fragment of group.items) {
        const mesh = fragment.mesh;
        if (!mesh) continue;

        const applyOpacity = (mat) => {
          if (!mat) return;
          mat.transparent = opacity < 1;
          mat.opacity = opacity;
          mat.needsUpdate = true;
        };

        if (Array.isArray(mesh.material)) {
          mesh.material.forEach(applyOpacity);
        } else {
          applyOpacity(mesh.material);
        }
      }
    }
  });
});

// ======== Initialize BIM UI Manager ========
// Initializes the BIM UI Manager from @thatopen/ui library
BUI.Manager.init();

// ======== Global Manual Refresh Button ========
// document.getElementById("manual-refresh-btn").addEventListener("click", async () => {
//   try {
//     document.getElementById("manual-refresh-btn").disabled = true;

//     const response = await fetch("./map_visualization.json");
//     const json = await response.json();
//     guidMapByFile = json;

//     for (let i = 0; i < viewerData.length; i++) {
//       const viewer = viewerData[i];
//       const model = viewer.fragments.groups.values().next().value;
//       if (!model || !model.name || !model.isLoaded) continue;

//       const fileKey = model.name.split(".")[0];
//       const colorGuidMap = guidMapByFile[fileKey];
//       if (!colorGuidMap) {
//         console.warn(`No GUIDs found for ${fileKey}`);
//         continue;
//       }

//       console.log(`Refreshing highlights for ${fileKey}...`);
//       await highlightGUIDs(viewer.world.components, viewer.world, colorGuidMap);
//     }

//     console.log("Manual highlight refresh completed with new JSON.");
//   } catch (err) {
//     console.error("Failed to reload JSON or apply highlights:", err);
//     alert("Highlight refresh failed: " + err.message);
//   } finally {
//     setTimeout(() => {
//       document.getElementById("manual-refresh-btn").disabled = false;
//     }, 2000);
//   }
// });


// // // ======== Per-Viewer "Reload IFC" Button Setup ========
// function createLoadIfcButton(container) {
//   const wrapper = document.createElement("div");
//   wrapper.className = "load-ifc-wrapper";

//   const button = document.createElement("button");
//   button.textContent = "Reload IFC";
//   button.className = "load-ifc-btn";

//   // Minimal styles for visibility
//   wrapper.style.position = "absolute";
//   wrapper.style.top = "10px";
//   wrapper.style.left = "10px";
//   wrapper.style.zIndex = "999";
//   wrapper.style.background = "white";
//   wrapper.style.padding = "6px";
//   wrapper.style.border = "1px solid #ccc";
//   wrapper.style.borderRadius = "6px";

//   // Test action
//   button.addEventListener("click", () => {
//     alert("Reload button clicked!");
//   });

//   wrapper.appendChild(button);
//   container.appendChild(wrapper); // <== simpler than insertBefore
// }

// async function createLoadIfcButton(container, viewer) {
//   const { world, classifier, indexer, hider } = viewer;
//   const components = world.components;

//   const wrapper = document.createElement("div");
//   wrapper.className = "load-ifc-wrapper";

//   const button = document.createElement("button");
//   button.textContent = "Reload IFC";
//   button.className = "load-ifc-btn";

//   const input = document.createElement("input");
//   input.type = "file";
//   input.accept = ".ifc";
//   input.style.display = "none";

//   button.addEventListener("click", () => input.click());

//   input.addEventListener("change", async (event) => {
//     const file = event.target.files[0];
//     if (!file) return;

//     try {
//       // Cleanup scene
//       for (const obj of world.scene.three.children) {
//         if (obj.type === "Group" && obj.name.endsWith(".ifc")) {
//           world.scene.three.remove(obj);
//         }
//       }

//       const arrayBuffer = await file.arrayBuffer();
//       const buffer = new Uint8Array(arrayBuffer);

//       const loader = components.get(OBC.IfcLoader);
//       await loader.setup();
//       const model = await loader.load(buffer, { useJSON: true });
//       if (!model) throw new Error("Model is undefined.");
//       model.name = file.name;

//       // Add name label
//       let nameLabel = container.querySelector(".ifc-name-label");
//       if (!nameLabel) {
//         nameLabel = document.createElement("div");
//         nameLabel.className = "ifc-name-label";
//         container.appendChild(nameLabel);
//       }
//       nameLabel.textContent = file.name;

//       world.scene.three.add(model);
//       await new Promise(resolve => requestAnimationFrame(resolve));

//       const fileKey = file.name.split(".")[0];
//       const colorMap = guidMapByFile[fileKey];

//       if (colorMap && typeof colorMap === "object") {
//         await highlightGUIDs(components, world, colorMap, file.name);
//       } else {
//         console.warn(`No highlight data found for fileKey: ${fileKey}`);
//       }

//       classifier.byEntity(model);
//       await indexer.process(model);

//       try {
//         await classifier.bySpatialStructure(model, {
//           isolate: new Set([WEBIFC.IFCBUILDINGSTOREY]),
//         });
//       } catch (e) {
//         console.warn("Spatial classification skipped:", e.message);
//       }

//       if (!classifier.list.spatialStructures) classifier.list.spatialStructures = {};
//       const storeys = classifier.find({ entities: ["IFCBUILDINGSTOREY"] });
//       if (storeys?.length) {
//         for (const storey of storeys) {
//           classifier.list.spatialStructures[storey.name || `Storey ${storey.id}`] = storey;
//         }
//       }

//       // Re-create viewer panel and global menu
//       createViewerMenu({ model, container, classifier, hider, indexer });
//       wrapper.remove(); // Remove reload button after load
//       createGlobalCategoryMenu();

//     } catch (e) {
//       console.error("Model loading failed:", e);
//       alert("Model could not be loaded: " + e.message);
//     }
//   });

//   wrapper.appendChild(button);
//   wrapper.appendChild(input);
//   container.insertBefore(wrapper, container.firstChild);
// }

// // Adds a manual reload button to a specific viewer container to load a new IFC file
// function createLoadIfcButton(container, components, world, classifier, indexer, hider) {
//   const wrapper = document.createElement("div");
//   wrapper.className = "load-ifc-wrapper";

//   const button = document.createElement("button");
//   button.textContent = "Reload IFC";
//   button.className = "load-ifc-btn";

//   const input = document.createElement("input");
//   input.type = "file";
//   input.accept = ".ifc";
//   input.style.display = "none";

//   button.addEventListener("click", () => input.click());

//   input.addEventListener("change", async (event) => {
//     const file = event.target.files[0];
//     if (!file) return;

//     try {
//       const arrayBuffer = await file.arrayBuffer();
//       const buffer = new Uint8Array(arrayBuffer);

//       const loader = components.get(OBC.IfcLoader);
//       await loader.setup();
//       const model = await loader.load(buffer, { useJSON: true });
//       if (!model) throw new Error("Model is undefined.");

//       model.name = file.name;

//       // IFC file name label:
//       let nameLabel = container.querySelector(".ifc-name-label");
//       if (!nameLabel) {
//         nameLabel = document.createElement("div");
//         nameLabel.className = "ifc-name-label";
//         container.appendChild(nameLabel);
//       }
//       nameLabel.textContent = file.name;

//       world.scene.three.add(model);

//       const fileKey = file.name.split(".")[0];
//       const guidList = guidMapByFile[fileKey]?.GUID;
//       await highlightGUIDs(components, world, guidList);

//       classifier.byEntity(model);
//       await indexer.process(model);

//       try {
//         await classifier.bySpatialStructure(model, {
//           isolate: new Set([WEBIFC.IFCBUILDINGSTOREY]),
//         });
//       } catch (e) {
//         console.warn("Spatial classification skipped:", e.message);
//       }

//       if (!classifier.list.spatialStructures) classifier.list.spatialStructures = {};
//       const storeys = classifier.find({ entities: ["IFCBUILDINGSTOREY"] });
//       if (storeys?.length) {
//         for (const storey of storeys) {
//           classifier.list.spatialStructures[storey.name || `Storey ${storey.id}`] = storey;
//         }
//       }

//       createViewerMenu({ model, container, classifier, hider, indexer });
//       wrapper.remove();
//       createGlobalCategoryMenu();

//     } catch (e) {
//       console.error("Model loading failed:", e);
//       alert("Model could not be loaded: " + e.message);
//     }
//   });

//   wrapper.appendChild(button);
//   wrapper.appendChild(input);
//   container.insertBefore(wrapper, container.firstChild);
// }
