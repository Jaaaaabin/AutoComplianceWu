
import networkx as nx
import plotly.graph_objects as go
from typing import Dict, List, Any

from Interfaces.utils import get_project_root

# =====================================================================================================
# CLASS - DependencyGraphSelector
# =====================================================================================================
class DependencyGraphSelector:

    # ===================================================
    # =================== setup =========================
    def __init__(self):

        self.values_op_cat = ['SPACE', 'WALL', 'DOOR', 'WINDOW', 'STAIR', 'COLUMN', 'SLAB', 'ROOF', 'RAMP']
        self.values_op_hier = ['Building', 'BuildingStorey', 'Space', 'Element', 'Element Family Type', 'Element Property']
        self.values_g_node = ['column', 'door', 'separationline', 'slab', 'space', 'stair', 'wall', 'window', 'ramp']
        
        self.op_cat_mapping = self._build_operation_category_mapping()

        self.graph2rvt_node_mapping = {k: ('room' if k == 'space' else k) for k in self.values_g_node}
        self.rvt2graph_node_mapping = {v: k for k, v in self.graph2rvt_node_mapping.items()}

    def _build_operation_category_mapping(self):

        op_cat_2_g_node, g_node_2_op_cat = {}, {}
        
        for cat in self.values_op_cat:
            mapped = cat.lower()
            if mapped in self.values_g_node:
                op_cat_2_g_node[cat] = mapped
                g_node_2_op_cat[mapped] = cat
        
        return  op_cat_2_g_node
    
    # ===================================================
    # ==================  class method  =================
    @classmethod
    def _group_v_by_type(
        cls, graph, node_list):
        """
        Group nodes by their type and return a dictionary with node types as keys.
        
        Args:
            graph: The graph containing the nodes
            node_list: List of node identifiers
            
        Returns:
            dict: Dictionary with node types as keys and lists of nodes as values
        """
        if not node_list:
            return {}
            
        dict_nodes = {}
        all_nodes = []
        for node in node_list:
            if node in graph.nodes:
                node_type = graph.nodes[node].get('type', 'unknown')
                if node_type not in dict_nodes:
                    dict_nodes[node_type] = []
                dict_nodes[node_type].append(node)
                all_nodes.append(node)
        
        # Remove duplicates from each list using set conversion
        for node_type in dict_nodes:
            dict_nodes[node_type] = list(set(dict_nodes[node_type]))
        
        # # Remove duplicates from all_nodes list
        # list_nodes = list(set(all_nodes))

        # return dict_nodes, list_nodes
        return dict_nodes
    
    @classmethod
    def scope_selection_via_space(
        cls, 
        graph, 
        hierarchy_name: str = None, 
        verbose: bool = False,
        **kwargs):

        if hierarchy_name is None:
            return {}
        
        mapping = {
            'Building': cls.scope_selector_building,
            'BuildingStorey': cls.scope_selector_buildingstorey,
            'Space': cls.scope_selector_space,
            'Element': cls.scope_selector_element,
            'Element Family Type': cls.scope_selector_element_family_type,
            'Element Property': cls.scope_selector_element_property,
        }
        
        selector_method = mapping.get(hierarchy_name)
        
        if selector_method:
            scope_node_list = selector_method(graph=graph, verbose=verbose,**kwargs)
            return cls._group_v_by_type(graph, scope_node_list)
        
        return {}
    
    # ===================================================
    # ================== static method  =================
    # ---------------------------------------------------
    # ---------------------------------------------------
    # Selection methods: scope_selectors_.. (@staticmethod)
    
    @staticmethod
    def scope_selector_building(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        """
        select nodes of the related building as scope  (via a space within the building)
        """

        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None
        
        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]
            
        # [FILTER] -----------------------------------
        if input_obj_space is None:
            print("[Warning] scope_selector_building | 'input_obj_space' is None.")
        # [FILTER] -----------------------------------

        if verbose:
            print("scope_selector_building")
        return all_nodes

    @staticmethod
    def scope_selector_buildingstorey(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        """
        select nodes of the related buildingstorey as scope (via a space within the buildingstorey)
        """

        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None

        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]

        # [FILTER] -----------------------------------
        if input_obj_space is None:
            print("[Warning] scope_selector_buildingstorey | 'input_obj_space' is None.")
            all_nodes = None
        else:
            # print(f"scope_selector_buildingstorey | 'input_obj_space' is {input_obj_space}.")
            level_id_from_input = node_input_obj_space['level_id']
            filter_result = DependencyGraphSelector._filter_selection_nodes_by_attribute(
                graph, all_nodes, 'level_id', level_id_from_input
            )
            all_nodes = filter_result['attr_pass']
        # [FILTER] -----------------------------------

        if verbose:
            print("scope_selector_buildingstorey")
        return all_nodes

    @staticmethod
    def scope_selector_space(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        """
        select nodes of the related space as scope (via a space itself)
        """

        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None
        
        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]

        # [FILTER] -----------------------------------
        if input_obj_space is None:
            print("[Warning] scope_selector_space | 'input_obj_space' is None.")
            all_nodes = None
        else:
            # print(f"scope_selector_space | 'input_obj_space' is {input_obj_space}.")
            # step 1 -> level
            level_id_from_input = node_input_obj_space['level_id']
            level_filter_result = DependencyGraphSelector._filter_selection_nodes_by_attribute(
                graph, all_nodes, 'level_id', level_id_from_input
            )
            all_nodes_at_level = level_filter_result['attr_pass']

            # step 2 -> space
            all_nodes = []
            edge_types = ['spatial_containment','adjacent_connectivity', 'accessible_connectivity']
        
            for e_t in edge_types:

                filter_result = DependencyGraphSelector._filter_selection_nodes_by_edge_features(
                    graph, all_nodes_at_level, input_obj_space, edge_type=e_t, verbose=verbose)
                e_t_all_nodes = filter_result['connected']
                all_nodes.extend(e_t_all_nodes)
    
                if verbose:
                    print(f"scope_selector_space | 'input_obj_space' is {input_obj_space} | edge_type: {e_t} | found {len(e_t_all_nodes)} nodes.")
    
        # [FILTER] -----------------------------------
         
        if verbose:
            print("scope_selector_space")
        return all_nodes

    @staticmethod
    def scope_selector_element(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        
        # TODO: scope_selector_element should be implemented differently from scope_selector_space.
        # -> then this should start from a non-space element but not input_obj_space. 
        
        # # Get all nodes that are NOT spaces.
        # all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() != 'space']
        
        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None

        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]

        # [FILTER] -----------------------------------
        if input_obj_space is None:
            print("[Warning] scope_selector_element | 'input_obj_space' is None.")
            all_nodes = None
        else:
            # print(f"scope_selector_space | 'input_obj_space' is {input_obj_space}.")
            # step 1 -> level
            level_id_from_input = node_input_obj_space['level_id']
            level_filter_result = DependencyGraphSelector._filter_selection_nodes_by_attribute(
                graph, all_nodes, 'level_id', level_id_from_input
            )
            all_nodes_at_level = level_filter_result['attr_pass']

            # step 2 -> space
            all_nodes = []
            edge_types = ['adjacent_connectivity', 'accessible_connectivity']
        
            for e_t in edge_types:
    
                filter_result = DependencyGraphSelector._filter_selection_nodes_by_edge_features(
                    graph, all_nodes_at_level, input_obj_space, edge_type=e_t, verbose=verbose)
                e_t_all_nodes = filter_result['connected']
                all_nodes.extend(e_t_all_nodes)
    
                if verbose:
                    print(f"scope_selector_element | 'input_obj_space' is {input_obj_space} | edge_type: {e_t} | found {len(e_t_all_nodes)} nodes.")
    
        # [FILTER] -----------------------------------

        if verbose:
            print("scope_selector_element")
        return all_nodes

    @staticmethod
    def scope_selector_element_family_type(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        
        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None
    
        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]

        # [FILTER] -----------------------------------
        # If any, apply any filters from kwargs
        # [FILTER] -----------------------------------
        
        if verbose:
            print("scope_selector_element_family_type (not implemented)")
        return all_nodes

    @staticmethod
    def scope_selector_element_property(
        graph,
        input_obj_space: str = None,
        out_node_type: str = None,
        verbose: bool = False,
        **kwargs):
        
        all_nodes = list(graph.nodes)
        node_input_obj_space = graph.nodes[input_obj_space] if input_obj_space is not None else None
        
        if out_node_type is not None:
            all_nodes = [n for n, d in graph.nodes(data=True) if d.get('type', '').lower() == out_node_type.lower()]

        # [FILTER] -----------------------------------
        # If any, apply any filters from kwargs
        # [FILTER] -----------------------------------
        
        if verbose:
            print("scope_selector_element_property (not implemented)")
        return all_nodes
    
    # ---------------------------------------------------------------
    # ---------------------------------------------------------------
    # Collection of 'ref_*' keys from operation['operation_params']

    @staticmethod
    def _is_ref_key(k):
        """Check if a key starts with 'ref'."""
        return isinstance(k, str) and k.startswith("ref")

    @staticmethod
    def _as_list(v):
        """Convert value to list, handling None and singletons."""
        if v is None:
            return []
        if isinstance(v, list):
            return v
        # allow singletons to be used as lists
        return [v]

    @staticmethod
    def collect_operation_parameter_reference_lists(
        operation_params: Dict[str, Any]) -> Dict[str, List[Any]]:
        """
        Return {ref_key: [values,...]} for all keys starting with 'ref'.
        Non-list values are coerced to single-element lists.
        """
        if not isinstance(operation_params, dict):
            raise ValueError("operation_params must be a dict, got {}".format(type(operation_params)))
        refs = {}
        for k, v in operation_params.items():
            if DependencyGraphSelector._is_ref_key(k):
                refs[k] = DependencyGraphSelector._as_list(v)
        return refs
    
    @staticmethod
    def _filter_selection_nodes_by_attribute(
        graph, node_list, attr_name, attr_value):
        
        node_attr_pass = []
        node_attr_fail = []
        node_attr_motexist = []
        
        for node_id in node_list:
            node_data = graph.nodes[node_id]
            
            if attr_name in node_data:
                # Node has the attribute
                if node_data[attr_name] == attr_value:
                    node_attr_pass.append(node_id)
                else:
                    node_attr_fail.append(node_id)
            else:
                # Node doesn't have the attribute
                node_attr_motexist.append(node_id)
        
        return {
            'attr_pass': node_attr_pass,
            'attr_fail': node_attr_fail,
            'attr_notexist': node_attr_motexist
        }
    
    @staticmethod
    # TODO. this might be one of the places it lead some issues.
    def _filter_selection_nodes_by_edge_features(
        graph,
        node_list, 
        ini_node, 
        edge_type: str = None, 
        edge_distance: int = 1,
        verbose: bool = False):
        
        connected_nodes = []
        not_connected_nodes = []
        not_in_graph_nodes = []
        
        # Validate that ini_node exists in the graph
        if ini_node not in graph.nodes:
    
            if verbose:
                print(f"[Warning] _filter_selection_nodes_by_edge_features | 'ini_node' {ini_node} not found in graph.")
    
            return {
                'connected': [],
                'not_connected': [],
                'not_in_graph': node_list
            }
        
        # Create a subgraph with only edges of the specified type
        edge_type_subgraph = nx.Graph()
        for u, v, data in graph.edges(data=True):
            if edge_type is None or data.get('edge_type') == edge_type:
                edge_type_subgraph.add_edge(u, v)
        
        # Find all nodes within edge_distance from ini_node in the edge_type subgraph
        try:
            # Precheck if ini_node exists in the edge_type_subgraph
            if ini_node not in edge_type_subgraph.nodes:
    
                if verbose:
                    print(f"[Warning] _filter_selection_nodes_by_edge_features | 'ini_node' {ini_node} not found in edge_type_subgraph ({edge_type}).")
                
                return {
                    'connected': [],
                    'not_connected': node_list,
                    'not_in_graph': []
                }
            
            # Use NetworkX's single_source_shortest_path_length to find nodes within distance
            distances = nx.single_source_shortest_path_length(edge_type_subgraph, ini_node, cutoff=edge_distance)
            reachable_nodes = set(distances.keys())

        except nx.NetworkXNoPath:
            # If no path exists, only ini_node is reachable
            reachable_nodes = {ini_node}
        
        # Filter the node_list based on connectivity
        for node_id in node_list:
            if node_id not in graph.nodes:
                not_in_graph_nodes.append(node_id)
            elif node_id in reachable_nodes:
                connected_nodes.append(node_id)
            else:
                not_connected_nodes.append(node_id)
        
        return {
            'connected': connected_nodes,
            'not_connected': not_connected_nodes,
            'not_in_graph': not_in_graph_nodes
        }
    
    # ---------------------------------------------------------------
    # ---------------------------------------------------------------
    # Propagation selection by node and edge types, subject to the operation update.
    @staticmethod
    def find_propagation_scope_by_v_e_types(
        graph,
        node_start,
        v_type,
        e_type
    ):
            
        # ----------------------------------------------------------------------
        # 0) Validate the starting node exists; if not, bail early with empties.
        # ----------------------------------------------------------------------
        if node_start not in graph:
            print("find_propagation_scope_by_v_e_types | node_start not in graph: {}".format(node_start))
            return [], {}

        # ----------------------------------------------------------------------
        # 1) Build a *filtered* simple graph G (undirected) that:
        #    - contains all nodes from `graph`,
        #    - contains only edges whose 'edge_type' matches `e_type` (if provided),
        #      otherwise includes all edges.
        #    This isolates the propagation to the desired edge subset.
        # ----------------------------------------------------------------------
        # Build filtered simple graph
        G = nx.Graph()
        G.add_nodes_from(graph.nodes())

        if e_type is None:
            for u, v in graph.edges():
                G.add_edge(u, v)
        else:
            for u, v, d in graph.edges(data=True):
                if d.get("edge_type") == e_type:
                    G.add_edge(u, v)
        
        # ----------------------------------------------------------------------
        # 2) Compute unweighted shortest-path distances (in hops) from `node_start`
        #    to all reachable nodes in G. Returns a dict {node_id: distance}.
        # ----------------------------------------------------------------------
        # Shortest-path distances from start
        distances = nx.single_source_shortest_path_length(G, node_start)
        
        # ----------------------------------------------------------------------
        # 3) Normalize the reporting strings for later use in the metadata.
        #    - edge_type_str: record whether we filtered by a specific edge type or 'any'
        #    - v_lower: lowercased target node type for case-insensitive equality matching
        # ----------------------------------------------------------------------
        edge_type_str = e_type if e_type is not None else "any"
        v_lower = (v_type or "").lower()
        
        # ----------------------------------------------------------------------
        # 4) Prepare result containers:
        #    - ordered: list of matching node ids (kept in sorted BFS order)
        #    - info:    per-node metadata capturing hop distance and match context
        # ----------------------------------------------------------------------
        ordered = []
        info = {}
    
        # ----------------------------------------------------------------------
        # 5) Iterate distances in a deterministic order:
        #    - Primary key: ascending hop distance from start
        #    - Secondary key: stringified node id (stable tie-breaker)
        #    For each node, include only if its node 'type' == `v_lower`.
        # ----------------------------------------------------------------------
        for nid, dist in sorted(distances.items(), key=lambda x: (x[1], str(x[0]))):
            node_t = str(graph.nodes[nid].get("type", "")).lower()
            if node_t == v_lower:
                ordered.append(nid)
                info[nid] = {
                    "distance": dist,
                    "node_type": node_t,
                    "edge_type": edge_type_str,
                    "distance_kind": "hops"
                }

        return ordered, info
    
    # ---------------------------------------------------------------
    # ---------------------------------------------------------------
    @staticmethod
    def set_space_propagation_scope(
        graph,
        source_space,
        spatial_hierarchy,
        relevant_e_types,
        first_v_type,
        second_v_type, # not used currently, however, the relevant_e_types already partially involve this.
    ):
        """
        source_space: always start via a space
        spatial_hierarchy: list of str, e.g. ['Element', 'Space', 'BuildingStorey'], it will be used to determine the propagation level.
            - 'Element'         -> only around the 'source_space', and using the same 'elements'.
            - 'Space'           -> around the 'source_space', and using the 'elements' within the space.
            - 'BuildingStorey'  -> around the level of the 'source_space', and using the 'elements' within the buildingstorey.
        e_type: str, e.g. 'accessible_connectivity'
        """

        # ----------------------------------------------------------------------
        # 1) Build a *filtered* simple graph G (undirected) that:
        
        if source_space not in graph:
            print("find_spatial_hierarchical_propagation_scope | node_start not in graph: {}".format(node_start))
            return [], {}
        
        # propagation via spaces needed or not
        node_start = None
        propagation_more_space = False
        ordered_spaces = []

        if  spatial_hierarchy == 'Element' or spatial_hierarchy == 'Space':

            # CASES: 'Space' or 'Element', always stay on the same space.
            ordered_spaces = [source_space]
            
        elif spatial_hierarchy == 'BuildingStorey' or spatial_hierarchy == 'Building':

            node_start = source_space
            propagation_more_space = True

            # CASES: 'BuildingStorey'  or 'Building'.
            e_type = 'accessible_connectivity'
            propagation_e_types = list(relevant_e_types.keys())
            
            if e_type in propagation_e_types:
                
                G = nx.Graph()
                G.add_nodes_from(graph.nodes())

                if e_type is None:
                    for u, v in graph.edges():
                        G.add_edge(u, v)
                else:
                    for u, v, d in graph.edges(data=True):
                        if d.get("edge_type") == e_type:
                            G.add_edge(u, v)
            
                # ----------------------------------------------------------------------
                # 2) Compute unweighted shortest-path distances (in hops) from `node_start`
                distances = nx.single_source_shortest_path_length(G, node_start) # Shortest-path distances from start
                
                # ----------------------------------------------------------------------
                # 3) Normalize the reporting strings for later use in the metadata.
                #    - edge_type_str: record whether we filtered by a specific edge type or 'any'
                #    - v_lower: lowercased target node type for case-insensitive equality matching
                # ----------------------------------------------------------------------
                v_lower = (first_v_type or "").lower()
            
                ordered_spaces = [
                    nid
                    for nid, dist in sorted(distances.items(), key=lambda x: (x[1], str(x[0])))
                    if str(graph.nodes[nid].get("type", "")).lower() == v_lower
                ]

        return propagation_more_space, ordered_spaces
    
    # ---------------------------------------------------------------
    # ---------------------------------------------------------------
    @staticmethod
    def from_element_to_element_by_e(
        graph,
        e_types,
        element_id,
        ):
        """
        From a stair, find all spaces and walls connected to it via the given edge types.
        """ 
        G = nx.Graph()
        G.add_nodes_from(graph.nodes())

        edge_type = e_types[0] if len(e_types) > 0 else None
        sub_type  = e_types[1] if len(e_types) > 1 else None

        for u, v, d in graph.edges(data=True):
            if d.get("edge_type") == edge_type and d.get("sub_type") == sub_type:
                G.add_edge(u, v)    # Collect neighbors of the given element_id in the filtered graph
        
        if element_id in G:
            connected_nodes = list(G.neighbors(element_id))
        else:
            connected_nodes = []

        # print(connected_nodes)
        return connected_nodes