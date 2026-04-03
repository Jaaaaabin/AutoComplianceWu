import os
import json
import pickle
import shutil
import networkx as nx
import plotly.graph_objects as go
import plotly.io as pio
from pathlib import Path
from collections import defaultdict
# from typing import Dict, List, Any

from mpl_toolkits.mplot3d import proj3d
from copy import deepcopy
from matplotlib import cm
from matplotlib.figure import Figure

from Interfaces.utils import angle_space_to_wall_projection, html_to_pdf
from Interfaces.utils import RED, RESET
from Interfaces.DependencyGraphSelector import DependencyGraphSelector

# =====================================================================================================
# CLASS - DependencyGraphConstructor
# =====================================================================================================

class DependencyGraphConstructor:

    def __init__(self, data_directory, graph_data_path):

        # Initialize data paths and main graph container
        self.data_directory = Path(data_directory)
        self.graph = nx.MultiGraph()
        self.graph_data_path = Path(graph_data_path)
        
        self.node_type_colors = {}
        self.edge_type_colors = {}
        
        # Plot-related attributes
        self.viz_config = {}
        self.node_traces = []
        self.edge_traces = []
        self.pos = {}

        self.mapping_database = defaultdict(dict)
        
        # Additional steps for major building elements [a revit authoring feature.]
        self._stair_enrichment()
        self._space_boundary_enrichment()
        self._structural_support_wall_refinement()
        
        self.edge_type_exclude = set()          # e.g., {'accessible_connectivity', ...}
        self.edge_subtype_exclude = {} 

        # Initialize the selector once for reuse
        self.selector = DependencyGraphSelector()

    # ================================================================
    # ========================= PRE FIX ==============================
    def _space_boundary_enrichment(self):
        """
        Pre-fixation step for space boundary:
        For each space, ensure 'boundary' attribute is a list of wall IDs.
        If 'boundary' is a single string, convert to list.
        If 'boundary' is missing or None, set to empty list.
        """

        try:
            wall_file = self.data_directory / "v-wall.json"
            space_file = self.data_directory / "v-space.json"

            if not space_file.exists() or not wall_file.exists():
                print("Space or Wall file not found.")
                return
            
            with open(wall_file, 'r') as f:
                wall_data = json.load(f)

            with open(space_file, 'r') as f:
                space_data = json.load(f)
    

            for s_id, space_attrs in space_data.items():
                
                list_wall_boundary = space_attrs.get('bound_phy', None)
                space_location = space_attrs.get('location', None)

                enriched_wall_boundary = defaultdict(list)
                if isinstance(list_wall_boundary, dict):
                    continue
                else:

                    if list_wall_boundary is not None and space_location is not None:
                        
                        if list_wall_boundary == []:
                            print(f"Warning: Space {s_id} has an empty wall boundary list.")
                            continue
                        
                        else:
                        
                            for w_id in list_wall_boundary:
                                if w_id in wall_data:
                                    wall_location = wall_data[w_id].get("location", None)
                                    if wall_location is not None:
                                        wall_space_angle = angle_space_to_wall_projection(
                                            space_location, wall_location)
                                    else:
                                        wall_space_angle = None
                                    
                                    enriched_wall_boundary[wall_space_angle].append(w_id)

                                else:
                                    print(f"Warning: Wall ID {w_id} in space {s_id} boundary not found in wall data.")
                    
                    space_data[s_id]['bound_phy'] = enriched_wall_boundary

            # Save the enriched space data back to file
            with open(space_file, 'w') as f:
                json.dump(space_data, f, indent=4)
            
        except Exception as e:
            print(f"Error in space boundary enrichment: {e}")
            return None

    def _structural_support_wall_refinement(self):

        try:
            wall_file = self.data_directory / "v-wall.json"
            structural_file = self.data_directory / "e-structural_support.json"

            if not wall_file.exists():
                print("Wall file not found.")
                return
            
            if not structural_file.exists():
                print("Structural support file not found.")
                return
            
            # Load wall data (read-only, no modifications)
            with open(wall_file, 'r') as f:
                wall_data = json.load(f)

            # Load structural support data
            with open(structural_file, 'r') as f:
                structural_data = json.load(f)

            # Filter wall-wall relationships to keep only those with different level_ids
            if "wall-wall" in structural_data:
                filtered_wall_wall = []
                
                for wall_pair in structural_data["wall-wall"]:
                    wall_id_1, wall_id_2 = wall_pair[0], wall_pair[1]
                    
                    # Get level_ids for both walls
                    level_1 = wall_data.get(wall_id_1, {}).get('level_id')
                    level_2 = wall_data.get(wall_id_2, {}).get('level_id')
                    
                    # Keep only if both walls exist and have different level_ids
                    if level_1 and level_2 and level_1 != level_2:
                        filtered_wall_wall.append(wall_pair)
                
                # Save ONLY the wall-wall data to file
                new_structural_data = {"wall-wall": filtered_wall_wall}
                
                with open(structural_file, 'w') as f:
                    json.dump(new_structural_data, f, indent=4)
                
                print(f"Filtered wall-wall relationships: kept {len(filtered_wall_wall)} pairs with different level_ids")

        except Exception as e:
            print(f"Error during structural support wall refinement: {e}")
    # def _structural_support_wall_refinement(self):
    #     try:
    #         wall_file = self.data_directory / "v-wall.json"
    #         structural_file = self.data_directory / "e-structural_support.json"

    #         if not wall_file.exists():
    #             print("Wall file not found.")
    #             return
            
    #         if not structural_file.exists():
    #             print("Structural support file not found.")
    #             return
            
    #         # Load wall data (read-only, no modifications)
    #         with open(wall_file, 'r') as f:
    #             wall_data = json.load(f)

    #         # Load structural support data
    #         with open(structural_file, 'r') as f:
    #             structural_data = json.load(f)

    #         # Filter wall-wall relationships to keep only those with different level_ids
    #         if "wall-wall" in structural_data:
    #             filtered_wall_wall = []
                
    #             for wall_pair in structural_data["wall-wall"]:
    #                 wall_id_1, wall_id_2 = wall_pair[0], wall_pair[1]
                    
    #                 # Get level_ids for both walls
    #                 level_1 = wall_data.get(wall_id_1, {}).get('level_id')
    #                 level_2 = wall_data.get(wall_id_2, {}).get('level_id')
                    
    #                 # Keep only if both walls exist and have different level_ids
    #                 if level_1 and level_2 and level_1 != level_2:
    #                     filtered_wall_wall.append(wall_pair)
                
    #             structural_data["wall-wall"] = filtered_wall_wall

    #             # Save the filtered structural support data back to file
    #             with open(structural_file, 'w') as f:
    #                 json.dump(structural_data, f, indent=4)
                
    #             print(f"Filtered wall-wall relationships: kept {len(filtered_wall_wall)} pairs with different level_ids")

    #     except Exception as e:
    #         print(f"Error during structural support wall refinement: {e}")

    def _stair_enrichment(self):
        """
        Pre-fixation step for stair node types:
        Step 1: Check if all items in v-stair.json have level_id and all are not None
        Step 2: If not, create mapping table (z(float) -> level_id(str)) from v-slab.json
        Step 3: For each stair, find closest slab level (z ≤ base_elevation) and assign level_id
        Step 4: Return None for stair if anything goes wrong
        """
        try:
            # Load stair and slab data
            stair_file = self.data_directory / "v-stair.json"
            slab_file = self.data_directory / "v-slab.json"
            
            if not stair_file.exists() or not slab_file.exists():
                print("Stair or Slab file not found")
                return
            
            with open(stair_file, 'r') as f:
                stair_data = json.load(f)
            with open(slab_file, 'r') as f:
                slab_data = json.load(f)
            
            # Step 1: Check if all stair items have level_id and all are not None
            all_have_level_id = True
            for stair_id, stair_attrs in stair_data.items():
                if 'level_id' not in stair_attrs or stair_attrs['level_id'] is None:
                    all_have_level_id = False
                    break
            if all_have_level_id:
                return
            
            # Step 2: Create mapping table (z(float) -> level_id(str)) from slab data
            elevation_to_level_mapping = {}
            for slab_id, slab_attrs in slab_data.items():
                if 'level_id' in slab_attrs and slab_attrs['level_id'] is not None:
                    # Use the z-coordinate from location as elevation
                    if 'location' in slab_attrs and len(slab_attrs['location']) >= 3:
                        z_elevation = float(slab_attrs['location'][2])
                        level_id = slab_attrs['level_id']
                        elevation_to_level_mapping[z_elevation] = level_id
            if not elevation_to_level_mapping:
                print("No valid elevation-to-level mapping found in slab data")
                return
            
            # Sort elevations for efficient lookup
            sorted_elevations = sorted(elevation_to_level_mapping.keys())
            
            # Step 3: For each stair, find closest slab level (z ≤ base_elevation) loacted lower than the stair,
            # assign level_id to the staire node.
            enriched_stair_data = {}
            for stair_id, stair_attrs in stair_data.items():
                try:
                    if 'base_elevation' in stair_attrs:
                        base_elevation = float(stair_attrs['base_elevation'])
                        
                        # Find the closest elevation that is ≤ base_elevation
                        closest_elevation = None
                        for elevation in sorted_elevations:
                            if elevation <= base_elevation:
                                closest_elevation = elevation
                            else:
                                break  # Stop when we exceed base_elevation
                        
                        if closest_elevation is not None:
                            # Create enriched stair data with level_id
                            enriched_stair_attrs = stair_attrs.copy()
                            enriched_stair_attrs['level_id'] = elevation_to_level_mapping[closest_elevation]
                            enriched_stair_data[stair_id] = enriched_stair_attrs
                        else:
                            enriched_stair_data[stair_id] = stair_attrs  # Keep original without level_id
                    else:
                        enriched_stair_data[stair_id] = stair_attrs  # Keep original
                        
                except (ValueError, TypeError) as e:
                    print(f"Error processing stair {stair_id}: {e}")
                    enriched_stair_data[stair_id] = stair_attrs  # Keep original
            
            # Step 4: Save enriched stair data back to file
            with open(stair_file, 'w') as f:
                json.dump(enriched_stair_data, f, indent=4)
            
        except Exception as e:
            print(f"Error in stair enrichment: {e}")
            return None

    # ================================================================
    # =================== GRAPH CONSTRUCTION =========================
    def configure_edge_filters(self, exclude_types=None, exclude_subtypes=None):
        """
        exclude_types: Iterable[str] of edge_type to drop entirely.
        exclude_subtypes: Dict[str, Iterable[str]], mapping edge_type -> subtypes to drop.
                        Use '*' key for subtypes to drop across all edge types.
        """
        if exclude_types:
            self.edge_type_exclude = set(exclude_types)
        if exclude_subtypes:
            self.edge_subtype_exclude = {k: set(v) for k, v in exclude_subtypes.items()}
            
    def build(self, mode: str = 'create'):
        """
        Load all nodes and edges into the graph.
        Process the node location to enable visualization following the realistic locations.
        """
        if mode == 'create':

            self._load_nodes()
            self._load_edges()

            with open(self.graph_data_path, "wb") as f:
                pickle.dump(self.graph, f)
            print(f"Graph successfully <created> with {self.graph.number_of_nodes()} nodes "
                f"and {self.graph.number_of_edges()} edges, saved to '{self.graph_data_path}'.")

        elif mode == 'load':
            
            if os.path.exists(self.graph_data_path):
                with open(self.graph_data_path, "rb") as f:
                    self.graph = pickle.load(f)
                print(f"Graph successfully <loaded> from '{self.graph_data_path}' with "
                      f"{self.graph.number_of_nodes()} nodes and {self.graph.number_of_edges()} edges.")
            else:
                raise FileNotFoundError(f"Graph file '{self.graph_data_path}' not found.")

        else:
            raise ValueError(f"The selected build mode ({mode}) is wrong.")
    
    def save_graph_gpickle(self, custom_path: str = None):
        """
        Saves the current graph to disk using pickle serialization.
        Overwrites the original graph path unless a custom path is provided.

        Parameters:
            custom_path (str): Optional custom file path to save the graph.
        """
        
        path_to_save = custom_path if custom_path else self.graph_data_path
        try:
            with open(path_to_save, "wb") as f:
                pickle.dump(self.graph, f)
            print(f"Graph saved with enriched attributes to '{path_to_save}'")
        except Exception as e:
            print(f"❌Failed to save graph: {e}")
            
    def reset_node_attribute_issues(self):
        for node_id in self.graph.nodes:
            self.graph.nodes[node_id]["issues"] = None
    
    def reset_node_attribute_suggestions(self):
        for node_id in self.graph.nodes:
            self.graph.nodes[node_id]["suggestions"] = None

    def _load_nodes(self):
        """
        Loads node data from all 'v-*.json' files.
        Automatically extracts node type from filename and stores as 'type'.
        Stores raw 3D/6D location as-is for later processing.
        """
        node_files = list(self.data_directory.glob("v-*.json"))

        for node_file in node_files:
            node_type = node_file.stem[2:]  # strip "v-" prefix
            with node_file.open('r') as f:
                node_dict = json.load(f)
            for node_id, attrs in node_dict.items():
                attrs.setdefault("label", node_id)
                self.graph.add_node(
                    node_id, type=node_type, **attrs)
    
    def _load_edges(self):
        """
        Loads edge data from all 'e-*.json' files.
        Stores edge_type and sub_type with each edge.
        """
        edge_files = sorted(self.data_directory.glob("e-*.json"))

        for edge_path in edge_files:
            edge_type = edge_path.stem[2:]  # remove 'e-' prefix

            if edge_type in self.edge_type_exclude:
                continue

            with edge_path.open('r') as f:
                edge_dict = json.load(f)
            
            local_excl = self.edge_subtype_exclude.get(edge_type, set())
            global_excl = self.edge_subtype_exclude.get('*', set())
            
            for sub_type, id_pairs in edge_dict.items():
            
                if sub_type in local_excl or sub_type in global_excl:
                    continue

                for source, target in id_pairs:
                    self.graph.add_edge(
                        source,
                        target,
                        edge_type=edge_type,
                        sub_type=sub_type)

    def export_v_e_to_json(self, v_path, e_path):
        """
        Exports graph node and edge data to JSON files for portability.
        """
        # Export nodes
        node_data = {
            str(node): data for node, data in self.graph.nodes(data=True)
        }
        with open(Path(v_path), 'w') as f:
            json.dump(node_data, f, indent=2)

        # Export edges
        edge_data = defaultdict(list)
        for u, v, data in self.graph.edges(data=True):
            edge_type = data.get("edge_type", "undefined")
            sub_type = data.get("sub_type", "undefined")
            edge_data[edge_type].append({
                "source": u,
                "target": v,
                "sub_type": sub_type,
                "attrs": {k: v for k, v in data.items() if k not in ["edge_type", "sub_type"]}
            })

        with open(Path(e_path), 'w') as f:
            json.dump(edge_data, f, indent=2)

        print("\U0001F4BE Graph node data (V) and edge data (E) saved.")
    # ================================================================

    # ================================================================
    # =================== VISUALIZATION SETUP =========================

    def setup_visualization(self, user_config=None):
        """
        Prepares layout and trace objects for Plotly rendering.
        """
        self._set_viz_config(user_config)
        
        self._normalize_node_locations()
        self._project_node_locations()
        
        self._generate_layout()
        self._set_node_traces_by_type()
        self._set_edge_traces_by_type()

    def _get_filtered_cmap(self, cmap_name, n_colors, drop_indices=None):
        """
        Get a list of RGB tuples from a colormap, with optional filtering.
        drop_indices: indices to remove (e.g., to skip bright ends)
        """
        base = cm.get_cmap(cmap_name)
        colors = [base(i / (n_colors - 1)) for i in range(n_colors)]

        if drop_indices:
            for i in sorted(drop_indices, reverse=True):
                if 0 <= i < len(colors):
                    del colors[i]

        return colors
    
    def _set_viz_config(self, user_config=None):
        """
        Initializes visualization configuration with default values and user overrides.
        """
        display_edge_color_palette = [
            (0.17, 0.63, 0.17, 0.33),           # green - accessible_connectivity
            (0.12, 0.47, 0.71, 0.33),           # blue - adjacent_connectivity
            (1.00, 0.50, 0.05, 0.33),           # orange - spatial_containment
            (0.60, 0.60, 0.60, 0.33)            # grey - structural_support
        ]
        display_node_color_palette = [
            (0.55, 0.55, 0.55, 0.33),           # column - dark grey
            (0.25, 0.70, 0.25, 0.66),           # door - green (swapped with stair)
            (0.20, 0.65, 0.20, 0.66),           # separationline - green
            (0.00, 0.00, 0.00, 0.33),           # slab - black
            (0.60, 0.80, 1.00, 0.33),           # space - light blue
            (1.00, 0.55, 0.10, 0.66),           # stair - orange (swapped with door)
            (0.10, 0.45, 0.75, 0.66),           # wall - blue
            (0.65, 0.65, 0.65, 0.33)            # window - mid grey
        ]
        
        default_config = {
            "node_size": 8,
            "node_color": "skyblue",
            "node_label_size": 5,
            "edge_width": 1.0,
            "edge_alpha": 0.6,
            "layout_seed": 42,
            "edge_color_palette": display_edge_color_palette,
            "node_color_palette": display_node_color_palette,
            "projection_elev": 35,
            "projection_azim": 35,
            }

        self.viz_config = {**default_config, **(user_config or {})}
    
    def _normalize_node_locations(self):
        """
        Normalizes all node locations to [x, y, z] format.
        """
        for node_id in self.graph.nodes:
            location = self.graph.nodes[node_id].get("location")
            if location:
                if len(location) == 6:
                    x = (location[0] + location[3]) / 2
                    y = (location[1] + location[4]) / 2
                    z = (location[2] + location[5]) / 2
                elif len(location) == 3:
                    x, y, z = location
                else:
                    print(f"Irregular location information found for node {node_id}.")
                    continue
                self.graph.nodes[node_id]["location"] = [x, y, z]
        
    def _project_node_locations(self):
        """
        Applies 3D to 2D projection to all nodes with normalized location information.
        Updates node attributes directly within the graph.
        """
        fig = Figure()
        ax = fig.add_subplot(111, projection='3d')
        ax.view_init(elev=self.viz_config.get("projection_elev", 20),
                     azim=self.viz_config.get("projection_azim", 30))
        proj = ax.get_proj()

        for node_id in self.graph.nodes:
            location = self.graph.nodes[node_id].get("location")
            if location and len(location) == 3:
                x, y, z = location
                x_proj, y_proj, _ = proj3d.proj_transform(x, y, z, proj)
                y_proj = -y_proj  # flip Y direction so that higher Z maps to higher Y
                self.graph.nodes[node_id]["_pos"] = (x_proj, y_proj)

    def _generate_layout(self):
        """
        Use real-world location if available, fallback to spring layout.
        """
        self.pos = {}
        use_fallback = False

        for node, data in self.graph.nodes(data=True):
            if "_pos" in data:
                self.pos[node] = data["_pos"]
            else:
                use_fallback = True

        if use_fallback or len(self.pos) != self.graph.number_of_nodes():
            print("\u26a0\ufe0f Using spring (as default) layout due to missing location data.")
            self.pos = nx.spring_layout(self.graph, seed=self.viz_config["layout_seed"])

    def _set_node_traces_by_type(self):
        """
        Groups nodes by 'type' and creates colored Plotly traces.
        """
        self.node_traces = []
        node_type_to_ids = defaultdict(list)
        node_type_to_labels = defaultdict(list)

        for node, data in self.graph.nodes(data=True):
            node_type = data.get("type", "unknown")
            node_type_to_ids[node_type].append(node)
            node_type_to_labels[node_type].append(data.get("label", node))

        color_palette = self.viz_config["node_color_palette"]
        self.node_type_colors = {t: color_palette[idx % len(color_palette)] for idx, t in enumerate(sorted(node_type_to_ids.keys()))}

        for node_type, ids in node_type_to_ids.items():
            labels = node_type_to_labels[node_type]
            x = [self.pos[n][0] for n in ids]
            y = [self.pos[n][1] for n in ids]
            color = self.node_type_colors[node_type]
            rgba = f"rgba({int(color[0]*255)}, {int(color[1]*255)}, {int(color[2]*255)}, 1.0)"

            trace = go.Scatter(
                x=x,
                y=y,
                mode='markers+text',
                text=labels,
                textposition='top center',
                hoverinfo='text',
                marker=dict(
                    showscale=False,
                    color=rgba,
                    size=self.viz_config["node_size"],
                    line_width=2
                ),
                textfont=dict(size=self.viz_config["node_label_size"]),
                name=f"V: {node_type}"
            )
            self.node_traces.append(trace)
    
    def _set_edge_traces_by_type(self):
        """
        Groups edges by 'edge_type' and creates colored Plotly traces.
        Assigns consistent colors per edge_type and stores them.
        """
        self.edge_traces = []

        edge_color_palette = self.viz_config["edge_color_palette"]
        edge_types = sorted({d["edge_type"] for _, _, d in self.graph.edges(data=True)})
        self.edge_type_colors = {
            edge_type: edge_color_palette[idx % len(edge_color_palette)]
            for idx, edge_type in enumerate(edge_types)
        }

        for edge_type in edge_types:
            x_edges, y_edges = [], []
            for u, v, d in self.graph.edges(data=True):
                if d["edge_type"] != edge_type:
                    continue
                x_edges += [self.pos[u][0], self.pos[v][0], None]
                y_edges += [self.pos[u][1], self.pos[v][1], None]

            color = self.edge_type_colors[edge_type]
            rgba = f"rgba({int(color[0]*255)}, {int(color[1]*255)}, {int(color[2]*255)}, {self.viz_config['edge_alpha']})"

            trace = go.Scatter(
                x=x_edges,
                y=y_edges,
                line=dict(width=self.viz_config["edge_width"], color=rgba),
                hoverinfo='none',
                mode='lines',
                name=f"E: {edge_type}"
            )
            self.edge_traces.append(trace)
    # ================================================================

    # ================================================================
    # ======================== PLOTTING,REUSING ======================

    def save_visualization_state(self, vis_state_index="base"):
        """
        Stores the current node and edge traces under a given name.
        Useful for restoring later for comparison or clean rendering.
        """

        if not hasattr(self, "_viz_states"):
            self._viz_states = {}

        self._viz_states[vis_state_index] = {
            "node_traces": list(self.node_traces),  # shallow copy is okay here
            "edge_traces": list(self.edge_traces)
        }
        print(f"Saved visualization state as '{vis_state_index}'. ")
    
    def restore_visualization_state(self, vis_state_index="base"):
        """
        Restores previously saved node/edge trace setup.
        """
        if hasattr(self, "_viz_states") and vis_state_index in self._viz_states:
            state = self._viz_states[vis_state_index]
            self.node_traces = list(state["node_traces"])
            self.edge_traces = list(state["edge_traces"])
            print(f"♻️ Restored visualization state '{vis_state_index}'.")
        else:
            print(f"⚠️ No saved visualization state under '{vis_state_index}'.")
    
    def create_visualization(
        self,
        vis_label=None,
        convert_html_to_pdf=True,
        ruleset_group_label=None,
        ):
        """
        Render the graph using Plotly and export to HTML.
        """
        fig = go.Figure(
            data=self.edge_traces + self.node_traces,
            layout=go.Layout(
                title=dict(
                    text="Dependency Graph of Main Building Components (Undirected)",
                    font=dict(size=16)
                ),
                showlegend=True,
                hovermode='closest',
                margin=dict(b=20, l=5, r=5, t=40),
                xaxis=dict(showgrid=False, zeroline=False),
                yaxis=dict(showgrid=False, zeroline=False),
                plot_bgcolor='white',
                paper_bgcolor='white',
            )
        )

        if vis_label is not None:
            output_path = self.data_directory / f"component_relationship_{str(vis_label)}.html"
        else:
            output_path = self.data_directory / f"component_relationship.html"
        
        fig.write_html(str(output_path))
        if convert_html_to_pdf:
            html_to_pdf(
                html_path=output_path,
                scale=1.5,
                width=1500,
                height=800,
                wait_time=3000)

        if ruleset_group_label is not None:
            copy_html = self.data_directory / f"component_relationship_{ruleset_group_label}.html"
            shutil.copy2(output_path, copy_html)
            if convert_html_to_pdf:
                copy_pdf = self.data_directory / f"component_relationship_{ruleset_group_label}.pdf"
                shutil.copy2(output_path.with_suffix('.pdf'), copy_pdf)
        
    # ================================================================
    # ======================== ISSUING ==============================

    def _find_issue_nodes(self, file_of_issues):
        """
        Internal: Maps each issue to a graph node by GUID.
        Returns:
            node_id_to_issue: dict of node_id -> issue metadata (index, clause, label)
        """

        file_of_issues = Path(file_of_issues)
        if not os.path.exists(file_of_issues):
            print ("⚠️ The global issue directory does not exist.")
            return
        
        node_to_issues = defaultdict(list)      # Matched by 'core_component_GUID

        with file_of_issues.open('r', encoding='utf-8') as f:
            issues = json.load(f)

        for issue in issues:
            
            # Task 1: Match the core node (component) of the current issue by 'core_component_GUID'
            core_node_guid = issue.get("core_component_GUID", [])
            
            # Task 2: Match other nodes by 'other_component_GUID' (excluding the primary one) 
            secondary_node_guids = issue.get("other_component_GUID", [])
            secondary_node_ids = set()

            core_node_id = None
            for node_id, data in self.graph.nodes(data=True):
                
                # Task 1
                # once a node is matched as core node, we can skip the current node for secondary matching
                if data.get("ifc_guid") == core_node_guid:
                    core_node_id = node_id
                    continue

                # Task 2
                if data.get("ifc_guid") in secondary_node_guids:
                    secondary_node_ids.add(node_id)
            
            if core_node_id is None:
                # the ramp is not extracted yet, thus cannot handle the related rules.
                continue
            else:                                       
                node_to_issues[core_node_id].append({
                    "clause": issue.get("regulation_clause", "unspecified clause"),
                    "guid": core_node_guid,
                    "variable_name": issue.get("checking_variable_name", "unspecified variable name"),
                    "required_value": issue.get("required_variable_value", "unspecified required value"),
                    "actual_value": issue.get("actual_variable_value", "unspecified actual value"),
                    "matched_secondary_nodes": list(secondary_node_ids),
                })
             
        return node_to_issues
    
    def _find_issue_all_related_nodes(self, guid_list):
        """
        Internal: Finds all node IDs whose 'other_component_GUID' contains any of the GUIDs in the list.
        
        Args:
            guid_list (list of str): List of building object GUIDs to match.
        
        Returns:
            matched_node_ids (list of str): List of node IDs whose 'other_component_GUID' includes any of the given GUIDs.
        """
        matched_node_ids = []

        for node_id, data in self.graph.nodes(data=True):
            all_guids = data.get("other_component_GUID", [])

            # Ensure it's a list before checking
            if isinstance(all_guids, list) and any(guid in all_guids for guid in guid_list):
                matched_node_ids.append(node_id)

        return matched_node_ids

    def store_issues_on_graph(
        self,
        file_of_issues,
        numbers_ibc_rules=None):
        
        """
        Loads design issues and stores them directly on graph nodes.
        Issues are attached under node attribute 'issues'.
        """

        flatten_numbers_ibc_rules = []
        if numbers_ibc_rules is not None:
            flatten_numbers_ibc_rules = [rule for group in numbers_ibc_rules.values() for rule in group]

        # Create a mapping point from id to issues.
        node_id_to_issue = self._find_issue_nodes(file_of_issues)
        if not node_id_to_issue:
            print("⚠️ No matching nodes found for any issues: {}".format(file_of_issues))
            return

        # Store the identified issues with dictionaries [list].
        for node_id, issues in node_id_to_issue.items():
            issue_list = []
            for issue in issues:
                # Optional: shorten clause if matches known short names
                issue_clause_info = next((nb_ibc for nb_ibc in flatten_numbers_ibc_rules if nb_ibc in issue['clause']), issue['clause'])

                issue_list.append({
                    "clause": issue_clause_info,
                    "variable_name": issue.get("variable_name", ""),
                    "required_value": issue.get("required_value", ""),
                    "actual_value": issue.get("actual_value", ""),
                    "matched_secondary_nodes": issue.get("matched_secondary_nodes", [])
                })
            self.graph.nodes[node_id]["issues"] = issue_list

    def highlight_issues_on_graph(self):
        """
        Visualizes issues stored in the graph under node attribute 'issues'.
        """
        x, y, text_labels, hover_texts, customdata = [], [], [], [], []

        for node_id, data in self.graph.nodes(data=True):
            issues = data.get("issues", [])
            if not issues or node_id not in self.pos:
                continue

            x.append(self.pos[node_id][0])
            y.append(self.pos[node_id][1])
            clauses = ", ".join(issue["clause"] for issue in issues)
            text_labels.append(f"<span style='color:#8B0000; white-space:nowrap;'>{'❗' * len(issues)}&nbsp;<b>{clauses}</b></span>")

            tooltip_lines = [f"Node ID: {node_id}"]
            for issue in issues:
                related_nodes = issue.get('matched_secondary_nodes', [])
                # limited_related = related_nodes[:5]
                # more_flag = " //..." if len(related_nodes) > 5 else ""
                tooltip_lines.append(
                    f"RegulationClause: {issue['clause']}<br>"
                    f"VariableName: {issue['variable_name']}<br>"
                    f"ValueRequired: {issue['required_value']}<br>"
                    f"ValueActual: {issue['actual_value']}<br>"
                    # f"Other Related Nodes: {', '.join(limited_related)}{more_flag}"
                )
            hover_texts.append("<br>".join(tooltip_lines))
            customdata.append(node_id)

        trace = go.Scatter(
            x=x,
            y=y,
            mode='markers+text',
            text=text_labels,
            textposition='top center',
            hoverinfo='text',
            hovertext=hover_texts,
            customdata=customdata,
            marker=dict(
                color="#8B0000",
                size=self.viz_config["node_size"] + 6,
                line=dict(width=3, color='black')
            ),
            name="Highlighted Issues"
        )

        self.node_traces.append(trace)
        print("Issue nodes highlighted in dark red with clause labels.")
    # ================================================================
    
    # ================================================================
    # ======================== SUGGESTING ============================

    def store_suggestions_on_graph(
        self, 
        file_of_suggestions):
        
        """
        Attaches design revision suggestions to graph nodes using clause suggestions.
        """

        with open(file_of_suggestions, 'r') as f:
            clause_suggestions = json.load(f)

        count = 0
        for node_id, data in self.graph.nodes(data=True):
            issues = data.get("issues", [])

            if issues is None:
                continue

            node_suggestions = []
            for issue in issues:
                clause = issue.get("clause", "")
                short_clause = clause.split()[-1] if "_" in clause else clause
                base_clause = short_clause.split()[0].strip()

                if base_clause in clause_suggestions:
                    base_suggestions  = clause_suggestions[base_clause].get("ppt_transformation_base", [])
                    
                    for s in base_suggestions:
                        if isinstance(s, dict):
                            annotated = s.copy()
                            annotated["related_issue_clause"] = clause
                            node_suggestions.append(annotated)

            if node_suggestions:
                self.graph.nodes[node_id]["suggestions"] = node_suggestions
                count += 1

        print("Suggestions attached to {}{}{} nodes.".format(RED, count, RESET))
    # ================================================================