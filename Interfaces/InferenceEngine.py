import random
import json
import yaml        
import os
import hashlib
import copy
from datetime import datetime
from collections import defaultdict
from itertools import product
from typing import Any, Dict, List, Tuple

from Interfaces.utils import _save_revision_log, get_project_root
from Interfaces.utils import value_to_list, parse_operation_type
from Interfaces.utils import GREEN, BLUE, RED, RESET, YELLOW
from Interfaces.iter_utils import react_operation

# =====================================================================================================
# CLASS - OperationArranger
# =====================================================================================================
class OperationArranger:
    """
    Pipeline: classify by clause → group by (op_type, x_val, y_val).
    Lookup paths are configurable via constructor kwargs.
    """

    def __init__(
        self,
        *,
        related_issue_clause_key: Tuple = ("metadata", "related_issue_clause"),
        localized_issue_key: Tuple = ("metadata", "localized_issue"),
    ):
        """
        Args:
            related_issue_clause_key: path to clause value(s) — string or list (default: metadata.related_issue_clause).
            localized_issue_key:      path to localized issue id (default: metadata.localized_issue).
        """
        self.related_issue_clause_key = related_issue_clause_key
        self.localized_issue_key = localized_issue_key

    # -------- static helpers --------
    @staticmethod
    def _normalize_parameters(params: Dict[str, Any]) -> Tuple:
        """Canonical hashable tuple from a params dict (keys sorted). Used by deduplicate()."""
        if not isinstance(params, dict):
            return (("~INVALID_PARAMS~", str(params)),)
        return tuple(sorted(params.items(), key=lambda kv: str(kv[0])))

    @staticmethod
    def _safe_nested(data: Dict[str, Any], path: Tuple, default: str = "UNKNOWN") -> str:
        """Traverse nested dict by path, return leaf as str. Returns default if any key is missing."""
        current: Any = data
        for key in path:
            if not isinstance(current, dict) or key not in current:
                return default
            current = current[key]
        return str(current) if current is not None else default

    @staticmethod
    def _to_number_or_string(value: Any) -> Any:
        """Coerce value to int → float → str. Ensures "2" and 2 map to the same bucket."""
        try:
            return int(value)
        except (ValueError, TypeError):
            try:
                return float(value)
            except (ValueError, TypeError):
                return str(value)

    def _get_clauses(self, op: Dict[str, Any]) -> List[Any]:
        """
        Return the clause list for an op. Checks top-level 'related_issue_clause' first
        (promoted by deduplicate()), then falls back to related_issue_clause_key path.
        Always returns a non-empty list; [None] if no clause found.
        """
        # Prefer the promoted top-level list written by deduplicate().
        top = op.get("related_issue_clause")
        if top is not None:
            raw = top
        else:
            # Fall back to the configured path (raw op, before dedup promotion).
            current: Any = op
            for key in self.related_issue_clause_key:
                if not isinstance(current, dict) or key not in current:
                    current = None
                    break
                current = current[key]
            raw = current

        if raw is None:
            return [None]
        if isinstance(raw, list):
            return raw if raw else [None]
        return [raw]

    def classify_by_hierarchy(
        self,
        operations: List[Dict[str, Any]],
        *,
        store_indices: bool = False,
    ) -> Dict[Tuple, Dict[str, List]]:
        """
        Group ops by clause → [ops]. Fans out when an op has multiple clauses.
        Ops with no clause land under None. store_indices=True stores positions instead of dicts.
        """

        grouped: Dict = defaultdict(list)
        for idx, op in enumerate(operations):
            for clause in self._get_clauses(op):
                grouped[clause].append(idx if store_indices else op)
        return dict(grouped)

    def group_by_coordinate_pairs(
        self,
        hierarchy: Dict[Tuple, Dict[str, List]],
    ) -> Dict[Tuple, Dict]:
        """
        Re-bucket ops per clause by (op_type, x_val, y_val). Strips metadata from each op.
        Returns: { clause: { (op_type, x_val, y_val): [ops] } }
        """
        result: Dict[Any, Dict] = {}

        for clause, all_ops in hierarchy.items():
            coordinate_groups: Dict = defaultdict(list)
            for op in all_ops:
                metadata = op.get("metadata", {})
                if not isinstance(metadata, dict):
                    metadata = {}
                params = op.get("params", {})
                if not isinstance(params, dict):
                    params = {}

                op_type = str(metadata.get("operation_type", "UNKNOWN"))
                x_key = metadata.get("first_iter_key")
                y_key = metadata.get("second_iter_key")
                x_val = self._to_number_or_string(params.get(x_key, "UNKNOWN")) if x_key else "UNKNOWN"
                y_val = self._to_number_or_string(params.get(y_key, "UNKNOWN")) if y_key else "UNKNOWN"

                coord_key = (op_type, x_val, y_val)
                cleaned = {k: v for k, v in op.items() if k != "metadata"}
                coordinate_groups[coord_key].append(cleaned)

            result[clause] = dict(coordinate_groups)

        self._print_summary(result)
        return result

    def _print_summary(
        self,
        grouped_operations: Dict[Tuple, Dict],
    ) -> None:
        """Print per-clause summary: op_type (x, y) → N ops. Totals at the end."""
        total_ops = 0
        total_pairs = 0
        line = "═" * 70
        print("\n" + line)
        print(BLUE + "SUMMARY OF COMBINATIONS ".center(70) + RESET)
        print(line)

        for clause, coordinate_groups in sorted(grouped_operations.items(), key=lambda x: str(x[0])):
            print("\n" + BLUE + "  Clause: {}".format(clause) + RESET)
            print("  " + "─" * 68)
            for (op_type, x_val, y_val), ops in coordinate_groups.items():
                total_ops += len(ops)
                total_pairs += 1
                print("     {:<8}  ({:>6}, {:>6})   {}{:>3} ops{}".format(
                    op_type, x_val, y_val, RED, len(ops), RESET))

        print("\n" + line)
        print(BLUE + "TOTAL".ljust(15) + "Pairs: {:>4}   Operations: {:>4}".format(
            total_pairs, total_ops) + RESET)
        print(line)

    def run(self, operations: List[Dict[str, Any]]) -> Dict[str, Dict]:
        """Deep-copy input, then: classify_by_hierarchy → group_by_coordinate_pairs."""
        ops = copy.deepcopy(operations)
        hierarchy = self.classify_by_hierarchy(ops)
        return self.group_by_coordinate_pairs(hierarchy)

# =====================================================================================================
# CLASS - InferenceEngine
# =====================================================================================================
class InferenceEngine:
    """
    Main engine for fuzzy inference and operator processing.
    Handles the collection, transformation, and rule-based filtering/merging of design revision operators.
    """
    
    def __init__(
        self,
        graph_builder,
        output_dir,
        filename_operators,
        filename_operations):
        """
        Initialize the inference engine with a dependency graph and output directory.
        Registers paths and collects issue nodes from the graph.
        """

        self.graph_builder = graph_builder
        self.issue_related_nodes = {}
        self.op_id_map = {}
        self.ops_get_dropped = {}
        self.ops_get_merged = {}

        self.project_root = get_project_root()
        self.input_dir_mechanism = os.path.join(self.project_root, 'Interfaces', 'databases', 'mechanism')
        self.input_dir_operator = os.path.join(self.project_root, 'Interfaces', 'databases', 'operation')
        self.operators_csv = os.path.join(self.input_dir_operator, 'operators.csv')

        self.output_dir = output_dir
        self.revision_operator_filename = filename_operators
        self.revision_operation_filenme = filename_operations
        self.path_pool_operation_revision = os.path.join(self.project_root, self.output_dir, 'pool_operation_revision.yaml')
                                              
        self.path_input_config_hierarchy = os.path.join(self.project_root, 'Interfaces', 'databases', 'operation', 'configs_hierarchy.json')
        self.path_input_config_operation = os.path.join(self.project_root, 'Interfaces', 'databases', 'operation', 'configs_operation.json')

        self.count_discard_by_mechanism_stair_against_narrow_space = 0
        self.count_discard_by_mechanism_wall_against_ext_wall = 0
        self.count_discard_by_mechanism_door_against_ext_wall = 0
        self.count_discard_by_mechanism_window_against_ext_wall = 0
        
        self.all_operators = {}
        self.all_operations = {}
        self.round_revision = 0 #track the round of revision.
        self.all_operations_by_round = defaultdict(dict) #track the operations by round.

        self._collect_issue_nodes()
        
        self._load_hierarchy_configs()
        self._load_operation_configs()
        self._load_contextualization_configs()

        self.all_mgr = defaultdict(dict)
        self.all_mgr_groups_operations = {}
        self.all_mgr_groups_operations_by_type_room = {}

    def _load_contextualization_configs(self):

        # only the accessible_connectivity is used for hierarchy propagation

        self.mapping_edges_by_hierarchy = {
            'Element': {
                'spatial_containment': ['wall-door','wall-window',],
            },
            'Space': {
                'spatial_containment': ['wall-door','wall-window',],
                'adjacent_connectivity':['space-wall', 'wall-stair'],
            },
            'BuildingStorey': {
                'spatial_containment': ['wall-door','wall-window',],
                'adjacent_connectivity':['space-wall', 'wall-stair'],
                'accessible_connectivity':['space-stair', 'space-door', 'space-separationline'] 
            },
            'BuildingStorey': {
                'spatial_containment': ['wall-door','wall-window',],
                'adjacent_connectivity':['space-wall', 'wall-stair'],
                'accessible_connectivity':['space-stair', 'space-door', 'space-separationline', 'stair-stair']
            }
            }
        
        # ---------------------------------------------------------------------------------------------
        self.component_fallback_ids = {
            'STAIR':  "2684153",
            'DOOR':   "2542697",
            'WINDOW': "2669015",
            'RAMP':   "2802882"
        }
        # ---------------------------------------------------------------------------------------------

        # ---------------------------------------------------------------------------------------------
        self.topfloor_stair_elementids = ["2684067", "2684153"]
        self.group_stair_elementids = [
            ['2684120','2523201', '2684153'],
            ['2522476',  '2684034', '2684067']]
        self.structural_relationship_affected_spaces = ['2730687', '2730680', '2730673']
        # ---------------------------------------------------------------------------------------------

        # ---------------------------------------------------------------------------------------------
        self.exclusion_space_for_stair = {'name': ['Mechanical', 'Storage', 'Toilet', 'Staircase', 'Office', 'Conference Room']}
        self.exclusion_wall_for_wall = {'comment': ['StairWall', 'ExternalWall']}
        self.exclusion_wall_for_door = {'comment': ['ExternalWall']}
        self.inclusion_wall_for_window = {'comment': ['ExternalWall']}
        # ---------------------------------------------------------------------------------------------
            
    def _load_hierarchy_configs(self):

        self.configs_hierarchy = None
        with open(self.path_input_config_hierarchy, "r", encoding="utf-8") as f:
            self.configs_hierarchy = json.load(f)

    # ---------------------------------------------
     
    def _load_operation_configs(self):

        self.configs_operation = None
        with open(self.path_input_config_operation, "r", encoding="utf-8") as f:
            self.configs_operation = json.load(f)

    # --------------------------------------------------
    # Issue related functions
    # --------------------------------------------------
    def _collect_issue_nodes(self):
        """
        Collect all nodes from the graph that have associated issues.
        Populates self.issue_related_nodes for further processing.
        """

        def _is_issue_node(data: dict) -> bool:
            """Check if a node contains valid issues."""
            issues = data.get("issues")
            return isinstance(issues, list) and len(issues) > 0

        result = {
            nid: data
            for nid, data in self.graph_builder.graph.nodes(data=True)
            if _is_issue_node(data)
        }
        
        self.issue_related_nodes = result

        # # get the detailed issue info for each node.
        # self._get_issue_info_related_nodes(verbose=False)
        return result
        
    def _get_issue_info_related_nodes(self, node_ids=None, verbose=False):
        """
        Return {node_id: node_attrs} for selected issue nodes.
        Reads from cache if available; falls back to scanning.
        """
        source = getattr(self, "issue_related_nodes", None) or self._collect_issue_nodes()
        if node_ids is None:
            node_ids = list(source.keys())

        out = {nid: source[nid] for nid in node_ids if nid in source}

        if verbose:
            for nid, data in out.items():
                issues = data.get("issues", [])
                suggestions = data.get("suggestions", [])
                print("Node ID: {}".format(nid))
                for i, issue in enumerate(issues, 1):
                    print("  Issue {}: Clause={}, Req={}, Act={}".format(
                        i, issue.get("clause"), issue.get("required_value"), issue.get("actual_value")
                    ))
                if suggestions:
                    print("  Suggestions: {}".format("; ".join(str(s) for s in suggestions)))
                print("")

        return out
    
    # --------------------------------------------------
    # general operator functions
    # --------------------------------------------------
    def _export_current_operators_json(self, operators_tag=None):

        path_revision_operator = os.path.join(self.output_dir, self.revision_operator_filename)
        if operators_tag is not None:
            path_revision_operator = path_revision_operator.replace('.json', '_{}.json'.format(operators_tag)) 

        with open(path_revision_operator, 'w', encoding='utf-8') as f:
            json.dump(self.all_operators, f, indent=2, ensure_ascii=False)
        print ("{}Update - operators{}, writing to {}".format(BLUE, RESET, path_revision_operator))
    
    # General exporter.
    def _export_current_operations_json(self, operations_tag=None):

        path_revision_operation = os.path.join(self.output_dir, self.revision_operation_filenme)
        if operations_tag is not None:
            path_revision_operation = path_revision_operation.replace('.json', '_{}.json'.format(operations_tag))

        with open(path_revision_operation, 'w', encoding='utf-8') as f:
            json.dump(self.all_operations, f, indent=2, ensure_ascii=False)
        print ("{}Update - operations{}, writing to {}".format(BLUE, RESET, path_revision_operation))
    
    # --------------------------------------------------
    # MAIN STEP 1: Formation of revision operations
    # --------------------------------------------------
    def _enumerate_operators(self):
        """
        Enumerate all operators from the structured revision operations.
        Populates self.op_id_map with unique IDs for each operator.
        """
        for node_id, clause_data in self.issue_revision_all_node.items():
            base_idx = 0
            for clause, clause_info in clause_data.items():
                base_idx_for_this_clause = base_idx
                for i, op in enumerate(clause_info.get("operators", [])):
                    op_id = f'{node_id}_{base_idx_for_this_clause+i}'
                    self.op_id_map[op_id] = op
                    base_idx = base_idx_for_this_clause + i + 1

    def formulate_revision_operators(self):
        """
        Constructs revision operations grouped by node_id and then by clause number.
        Exports the structured result to a JSON file and enumerates operators for rule processing.
        
        Outputs to self.op_id_map.
        """
        self.issue_revision_all_node = {}

        for node_id, node_data in self.issue_related_nodes.items():

            suggestions = node_data.get("suggestions", [])
            issues = node_data.get("issues", [])
            
            # Prepare a nested structure per clause
            clause_grouped = {}
            for issue in issues:
                clause = issue.get("clause")
                if clause:
                    if clause not in clause_grouped:
                        clause_grouped[clause] = {"issues": [], "operators": []}
                    clause_grouped[clause]["issues"].append(issue)
            
            for suggestion in suggestions:
                clause = suggestion.get("related_issue_clause")
                filtered_suggestion = {k: v for k, v in suggestion.items() if k != "rationale"}
                if clause not in clause_grouped:
                    clause_grouped[clause] = {"issues": [], "operators": []}
                clause_grouped[clause]["operators"].append(filtered_suggestion)

            if clause_grouped:
                self.issue_revision_all_node[str(node_id)] = clause_grouped
                
        # from here we have the numbers for the operators.
        self._enumerate_operators() 
        print(f"Enumerated {len(self.op_id_map)} operators (stored in 'self.op_id_map') for {len(self.issue_revision_all_node)} nodes.")

    def operator_formalization(self):
        """
        Build up operators by enriching them with operation parameters and hierarchy info.
        Outputs to self.all_operators and exports to JSON (operators.json).
        """
        operators = copy.deepcopy(self.op_id_map)

        # ---------------------------------------------------
        # relating via 'component_category'
        for op_key, op_values in operators.items():

            op_component_cat = op_values['component_category']
            op_change_operation = op_values.get('change_operation')
            
            # Create a pair key for counting
            data_required_all = self.configs_operation.get(op_component_cat, {}).get(op_change_operation, None)
            
            # Store the node/Revit ID prefix once here so downstream methods don't recompute it.
            operators[op_key]['issue_source'] = op_key.split('_')[0] if '_' in op_key else op_key

            # ---------------------------------------------------'params'
            data_change_operation_params = data_required_all.get('params', None) if data_required_all else None
            if data_change_operation_params:
                operators[op_key]['operation_params'] = data_change_operation_params
            else:
                operators[op_key]['operation_params'] = None
            # ---------------------------------------------------'hierarchy'
            data_change_operation_hierarchy = data_required_all.get('hierarchy', None) if data_required_all else None
            if data_change_operation_hierarchy:
                operators[op_key]['operation_hierarchy'] = data_change_operation_hierarchy
            else:
                operators[op_key]['operation_hierarchy'] = None

        # end
        self.all_operators = operators

        # writeout
        self._export_current_operators_json()

    def operators_cleaning(self, export_json=False, verbose=False):
        """
        Sequential operator cleaning to exclude operators out of scope and resolve conflicts.
        Clean1. Remove operators acting on COLUMN, SLAB, ROOF components.
        Clean2. Remove operators acting on SWAP, DELETE operations, and WALL+CREATE.
        Clean3. Remove operators whose spatial_hierarchy is not supported by the operation config.
        Clean4. Within each node-id group, group by (component_category, change_operation) and
                keep only the operator with the highest spatial hierarchy rank.
                Covers two sub-cases in one pass:
                  a) Exact duplicates (same category + operation + hierarchy) -> keep first.
                  b) Cross-hierarchy conflicts (same category + operation, different hierarchy) -> keep highest rank.
        Outputs to self.all_operators and exports to JSON (operators_clean.json).
        """
        operators_tag = '1_clean'
        operations = copy.deepcopy(self.all_operators)

        def _log_drop(tag, reason, dropped_key, dropped_op, kept_key=None, kept_op=None):
            """Uniform drop-log format used across all Clean steps."""
            def _op_line(label, key, op):
                return (f'  {label:<8}{key}: '
                        f'{op.get("component_category")} | {op.get("change_operation")} | '
                        f'{op.get("spatial_hierarchy")} | clause={op.get("related_issue_clause")}')
            lines = [f'[{tag}] {reason}', _op_line('DROPPED', dropped_key, dropped_op)]
            if kept_key and kept_op:
                lines.append(_op_line('KEPT', kept_key, kept_op))
            print('\n'.join(lines))

        # ----------------------------------------------------
        keys_to_clean = []
        for op_key, op_values in operations.items():
            component_category = op_values.get('component_category', '')
            change_operation   = op_values.get('change_operation', '')

            if component_category in {'COLUMN', 'SLAB', 'ROOF'}:                 # Clean1
                keys_to_clean.append(op_key)
                if verbose:
                    _log_drop('Clean1', f'unsupported component: {component_category}', op_key, op_values)

            elif change_operation in {'SWAP', 'DELETE'}:                          # Clean2
                keys_to_clean.append(op_key)
                if verbose:
                    _log_drop('Clean2', f'unsupported operation: {change_operation}', op_key, op_values)

            elif change_operation == 'CREATE' and component_category == 'WALL':   # Clean2
                keys_to_clean.append(op_key)
                if verbose:
                    _log_drop('Clean2', 'WALL+CREATE not supported', op_key, op_values)

        for key in keys_to_clean:
            operations.pop(key, None)

        # ----------------------------------------------------
        # Clean3 Remove unsupported spatial_hierarchy for the authoring tool
        keys_to_clean = []
        for op_key in operations:
            op = operations[op_key]
            spatial_hierarchy = op.get("spatial_hierarchy", "")
            if spatial_hierarchy not in (op.get("operation_hierarchy") or []):
                keys_to_clean.append(op_key)
                if verbose:
                    _log_drop('Clean3', f'unsupported spatial hierarchy: {spatial_hierarchy}', op_key, op)

        for key in keys_to_clean:
            operations.pop(key, None)

        # ----------------------------------------------------
        # Clean4: Within each node-id group, group by (component_category, change_operation).
        # Keep only the operator with the highest spatial hierarchy rank.
        # Covers: (a) exact duplicates -> first wins, (b) cross-hierarchy -> highest rank wins.
        # Rank is read from configs_hierarchy.json — lower value = higher priority.
        hierarchy_rank = {h: v['rank'] for h, v in self.configs_hierarchy.items()}

        def _rank(k):
            sh = operations[k].get('spatial_hierarchy', '')
            return hierarchy_rank.get(sh, len(hierarchy_rank))

        def _normalize_clause(op, issue_source_ifc_guid):
            """Ensure related_issue_clause is always a list on the operator."""
            
            clause = op.get('related_issue_clause', '')
            issue = issue_source_ifc_guid
            issue_clause = f"{clause}-{issue}" if issue and clause else None

            if not isinstance(issue_clause, list):
                op['related_issue_clause'] = [issue_clause] if issue_clause else []

        def _merge_clause(src_op, dst_op):
            """Append clauses from src into dst without duplicates."""
            for c in src_op.get('related_issue_clause', []):
                if c and c not in dst_op['related_issue_clause']:
                    dst_op['related_issue_clause'].append(c)

        # Normalize all operators to list-form clause upfront.

        for op in operations.values():
            issue_source_ifc_guid = self.graph_builder.graph.nodes.get(op.get('issue_source'), {}).get("ifc_guid")
            if issue_source_ifc_guid:
                _normalize_clause(op, issue_source_ifc_guid)

        keys_to_clean = []
        subgroups = {}
        for op_key in operations:
            group_key = operations[op_key].get('issue_source') or op_key.split('_')[0]
            subgroups.setdefault(group_key, []).append(op_key)

        for group_keys in subgroups.values():
            combo_map = {}
            for op_key in group_keys:
                op = operations[op_key]
                combo = (op.get('component_category'), op.get('change_operation'))
                combo_map.setdefault(combo, []).append(op_key)

            for op_keys in combo_map.values():
                if len(op_keys) < 2:
                    continue
                best_key = min(op_keys, key=_rank)
                kept_op  = operations[best_key]
                for op_key in op_keys:
                    if op_key != best_key:
                        dropped_op = operations[op_key]
                        kept_sh    = kept_op.get('spatial_hierarchy')
                        dropped_sh = dropped_op.get('spatial_hierarchy')
                        # Always merge clause into winner so no clause info is lost,
                        # whether dropped due to exact duplicate or lower hierarchy rank.
                        _merge_clause(dropped_op, kept_op)
                        keys_to_clean.append(op_key)
                        if verbose:
                            reason = 'exact duplicate' if dropped_sh == kept_sh else f'lower hierarchy ({dropped_sh} < {kept_sh})'
                            _log_drop('Clean4', reason, op_key, dropped_op, best_key, kept_op)

        for key in keys_to_clean:
            operations.pop(key, None)

        # ending
        self.all_operators = operations

        # writeout
        if export_json:
            self._export_current_operators_json(operators_tag=operators_tag)

    def operators_issue_management(self, export_json=False, verbose=False):
        """
        manage 
        Link mechanisms are as follows to connect operators that are potentially interconnected with same issues.
        Identify operators associated with same number of "related_issue_clause"
        - "related_issue_clause", 
        -- "issue_localization"
        ---- ("component_category", "change_operation")
        --------"spatial_hierarchy" 
        
        Outputs to self.op_id_map. and exports to JSON (operators_issue_management.json).
        """

        # Initialize issue management.
        self.op_manage_map = {}
        issue_management_tag = 'issue_management'
        operations = copy.deepcopy(self.all_operators)
        
        # ----------------------------------------------------    
        # Management Basics - Division based on:
        # 1. first by clause number
        # 2. then by related ID
        # 3. then by pair of (component_category, change_operation)
        # 4. hierarchical levels of the operators.
        issue_management = defaultdict(
            lambda: defaultdict(
                lambda: defaultdict(
                    lambda: defaultdict(list))))
        
        for op_key, op_values in operations.items():

            raw_clause = op_values.get('related_issue_clause', '')
            # related_issue_clause may be a list after Clean4 normalization; iterate all entries.
            clauses = raw_clause if isinstance(raw_clause, list) else ([raw_clause] if raw_clause else [])
            category = op_values.get('component_category', '')
            change_op = op_values.get('change_operation', '')
            spatial_hierarchy = op_values.get('spatial_hierarchy', '')

            if clauses and category and change_op:
                basic_key = f"{category},{change_op}"
                related_id = op_values.get('issue_source') or (op_key.split('_')[0] if '_' in op_key else op_key)
                for clause in clauses:
                    if not clause:
                        continue
                    clause_num = clause.split('.')[0] if '.' in clause else clause
                    issue_management[
                        clause_num][
                            related_id][
                                basic_key][
                                    spatial_hierarchy].append(op_key)

        # Store only the advanced mapping directly
        self.op_manage_map = dict(issue_management)
        self.op_manage_map = dict(sorted(self.op_manage_map.items()))   # reorder

        # writeout
        if export_json:
            path_revision_operator = os.path.join(self.output_dir, self.revision_operator_filename)
            issue_management_json_path = path_revision_operator.replace('.json', '_{}.json'.format(issue_management_tag)) 
            with open(issue_management_json_path, 'w', encoding='utf-8') as f:
                json.dump(self.op_manage_map, f, indent=2, ensure_ascii=False)
            print ("{}Updates on operator issue management{}, writing to {}".format(BLUE, RESET, issue_management_json_path))

    def operators_graph_alignment(self, export_json=False, verbose=False):
        """
        Align references in operation parameters to actual graph node IDs.
        Specifically, replace 'ref_*' keys in operation_params with corresponding node IDs from the graph
        """

        operators_tag = '2_alignment'
        basic_selector = self.graph_builder.selector
        tempo_operations = copy.deepcopy(self.all_operators) # copied temporary varibale for iteration.

        # Pre-build mapping list once to avoid re-iterating the full dict per parameter.
        rvt_mapping_items = list(basic_selector.rvt2graph_node_mapping.items())

        for op_key, op_values in tempo_operations.items():

            op_params = op_values['operation_params']
            if not isinstance(op_params, dict):
                raise ValueError(f"Operator {op_key} has invalid 'operation_params' data format.")

            for param_k, param_v in op_params.items():

                if param_k.startswith("ref"):

                    # align the mapping keys
                    node_key_ref_node = next(
                        (g for rvt, g in rvt_mapping_items if rvt in param_k), None)
                    
                    # direct modification on self.all_operators.
                    self.all_operators[op_key]['operation_params'][param_k] = node_key_ref_node
                    
                else:
                    continue

        # writeout
        if export_json:
            self._export_current_operators_json(operators_tag=operators_tag)
    
    # --------------------------------------------------
    # use hierarchy information for contextualization.
    def operators_contextualization(
        self,
        export_json=False,
        verbose=False):
        """
        Contextualizes each operator by resolving iteration keys and
        selecting the relevant scope nodes from the dependency graph.
        """
        
        operators_tag = '3_context'
        graph_selector = self.graph_builder.selector

        for optor_k, optor_v in self.all_operators.items():

            # ------------------------------------------------------------------------------------------------------
            # step1: precheck for operation parameters and find the first operation with ref_* keys
            first_iter_key = None
            if not optor_v['operation_params']:
                print(f"[Warning] No operation parameters found for {optor_k}.")
                continue
            
            operation_params_ref_groups = graph_selector.collect_operation_parameter_reference_lists(
                optor_v['operation_params'])
            
            # ------------------------------------------------------------------------------------------------------
            # step2: determine the first_iter_key and second_iter_key for contextualization.
            # first_iter_key.
            if not operation_params_ref_groups:
                print(f"[Warning] No ref_* keys found in operation parameters for {optor_k}.")
                continue

            for key, _ in operation_params_ref_groups.items():
                # 'org' is a personal helper key for authoring execution.
                if 'room' in key and 'org' not in key:
                    first_iter_key = key
                    break
            
            if first_iter_key:

                # second_iter_key.
                # if the first iteration key has been found [based on 'localized issues'], we add second iteration key [based on 'component_category']
                rest_iter_keys = [k for k in operation_params_ref_groups.keys() if k != first_iter_key]
                
                comp_key = optor_v.get('component_category', None)
                if comp_key:
                    second_iter_key = next((k for k in rest_iter_keys if comp_key.lower() in k.lower()), None)
                else:
                    second_iter_key = None

                # assign both the first and second iter keys.
                self.all_operators[optor_k]['first_iter_key'] = first_iter_key
                self.all_operators[optor_k]['second_iter_key'] = second_iter_key
        
        # ------------------------------------------------------------------------------------------------------
        # step3: process the spatial hierarchy based on the first_iter_key.
        # Currently we have 'Element', 'Space', 'BuildingStorey' - extendable !
        
        tempo_operations = copy.deepcopy(self.all_operators) # copied temporary variable for iteration.

        # Pre-cache node attributes to avoid repeated NetworkX lookups inside the operator loop.
        node_attr_cache = {
            n: {'name': d.get('name'), 'level_id': d.get('level_id')}
            for n, d in self.graph_builder.graph.nodes(data=True)
        }

        for optor_k, optor_v in tempo_operations.items():
            
            optor_spatial_hierarchy = optor_v.get('spatial_hierarchy', '')
            selection_source_space = optor_v.get('issue_source', '')

            # ------------multi-level contextualization | first key 
            node_type_first_key = optor_v['operation_params'][optor_v['first_iter_key']]
            node_type_second_key = optor_v['operation_params'][optor_v['second_iter_key']]
            
            relevant_e_types = {}
            general_e_types = self.mapping_edges_by_hierarchy.get(optor_spatial_hierarchy,None)
            for key, values in general_e_types.items():
                    # new_vals = [v for v in values if any(t in v for t in ['space', 'door'])]
                    new_vals = [v for v in values if any(t in v for t in [node_type_first_key, node_type_second_key])]
                    if new_vals:  # only keep non-empty lists
                        relevant_e_types[key] = new_vals
            
            propagation_more_space, space_ordered = graph_selector.set_space_propagation_scope(
                graph=self.graph_builder.graph,
                source_space=selection_source_space,
                spatial_hierarchy=optor_spatial_hierarchy,
                relevant_e_types=relevant_e_types,
                first_v_type=node_type_first_key,
                second_v_type=node_type_second_key,
            )

            scope_nodes_results = {}
            selection_source_ordered = None

            if not propagation_more_space:
                # ---------------------------------- hierarchy level = 'Element' or 'Space'
                
                selection_source_ordered = space_ordered
                s_source = selection_source_ordered[0]
                res = graph_selector.scope_selection_via_space(
                    self.graph_builder.graph, 
                    'Space',
                    input_obj_space=s_source,
                    verbose=verbose,
                )
                # store per-source result
                scope_nodes_results[s_source] = res

            else:
                # ---------------------------------- hierarchy level = 'BuildingStorey' or 'Building'
                reference_level_space = node_attr_cache[space_ordered[0]]['level_id']
                print ("*" * 25)
                print (f"[contextualization - INFO] number of space before filtering {len(space_ordered)} for operator {optor_k}")


                space_ordered_filtered_by_exclusion_space_for_stair = [
                    s for s in space_ordered
                    if all(
                        node_attr_cache[s].get(exclusion_k) not in exclusion_vals
                        for exclusion_k, exclusion_vals in self.exclusion_space_for_stair.items()
                    )
                    and node_attr_cache[s]['level_id'] == reference_level_space
                ]
                print (f"[contextualization - INFO] number of space after filtering {len(space_ordered_filtered_by_exclusion_space_for_stair)} for operator {optor_k}")
                print ("*" * 25)
        
                selection_source_ordered = space_ordered_filtered_by_exclusion_space_for_stair
                for s_source in selection_source_ordered:
                    res = graph_selector.scope_selection_via_space(
                        self.graph_builder.graph, 
                        'Space',
                        input_obj_space=s_source,
                        verbose=verbose,
                    )
                    # store per-source result
                    scope_nodes_results[s_source] = res
            
            # assign all results at once
            self.all_operators[optor_k]['scope_nodes'] = scope_nodes_results
            self.all_operators[optor_k]['scope_sources_ordered'] = selection_source_ordered
            self.all_operators[optor_k]['edges_by_hierarchy'] = self.mapping_edges_by_hierarchy.get(optor_spatial_hierarchy, None)

        # writeout
        if export_json:
            self._export_current_operators_json(operators_tag=operators_tag)
        
    # ==================================================
    # Operator2Operation
    # ==================================================
    def _iter_final_keys(self, ops=None):
        """
        Yield tuples (group_key, issue_key, op_key, scope_key, optor_k)
        for each leaf string under self.all_operations.
        """

        if ops is None:
            raise ValueError("ops parameter is required.")

        for group_key, group_dict in ops.items():
            if not isinstance(group_dict, dict):
                continue
            for issue_key, issue_dict in group_dict.items():
                if not isinstance(issue_dict, dict):
                    continue
                for op_key, scope_dict in issue_dict.items():
                    # e.g., "DOOR,CREATE" -> { "Space": ["2686..._0"] }
                    if not isinstance(scope_dict, dict):
                        continue
                    for scope_key, values in scope_dict.items():
                        # values is expected to be a list of strings like "2686..._0"
                        if isinstance(values, (list, tuple)):
                            for optor_k in values:
                                yield (group_key, issue_key, op_key, scope_key, optor_k)
                        elif isinstance(values, dict):
                            # if ever nested deeper in the future
                            for optor_k in values.keys():
                                yield (group_key, issue_key, op_key, scope_key, optor_k)

    # fuzzy operations 
    def operators_to_operations_inter_fuzzy(self, verbose=False):

        # ==================================================
        # Part 1: Load operators to operations self.all_operators -> self.all_operations.

        operations_tag = 'inter-fuzzy'

        # Initialize storage for operations.
        if self.all_operations:
            print("[INFO] Fuzzy operations should be empty. ")
            self.all_operations = {}

        for k_rule_clause, k_localized_issue, k_op, k_hier, k_operator in self._iter_final_keys(ops=self.op_manage_map):
            
            # Link to the operator details.
            operator = self.all_operators.get(k_operator)
            if operator is None:
                print("[INFO] operator not found for optor_k={}".format(k_operator))
                continue

            # Create a bucket per rule clause, then map operator-id -> package
            rule_bucket = self.all_operations.setdefault(k_rule_clause, {})

            # Build a lightweight package snapshot from the operator for downstream use
            pkg = {
                "localized_issue": k_localized_issue,
                "related_issue_clause": k_rule_clause,
                "operation_type": k_op,
                "operation_hierarchy": k_hier,
                "operator_id": k_operator,
                "first_iter_key": operator.get("first_iter_key"),
                "second_iter_key": operator.get("second_iter_key"),
                "scope_nodes": operator.get("scope_nodes", {}),
                "scope_sources_ordered": operator.get("scope_sources_ordered", []),
                "operation_params": operator.get("operation_params", {}),
                "edeges_by_hierarchy": operator.get("edges_by_hierarchy", {}),
            }

            # Store or merge (avoids overwriting if encountered again)
            existing = rule_bucket.get(k_operator)
            if existing is None:
                rule_bucket[k_operator] = pkg
            else:
                # simple merge strategy (keep existing keys, update missing ones)
                for kk, vv in pkg.items():
                    if kk not in existing or existing[kk] in (None, [], {}):
                        existing[kk] = vv
        
        # ==================================================
        # Part 2: Specify self.all_operations in more details.
        # Setup the graph selector.
        tempo_operations = copy.deepcopy(self.all_operations) # copied temporary varibale for iteration.
        self.all_operations = defaultdict(dict)  # reset to empty for fresh population
        graph_selector = self.graph_builder.selector

        for k_rule_clause, rule_bucket in tempo_operations.items():

            # top loop level: rule_clause
            operations_per_rule_clause = []

            for k_operator, op_pkg in rule_bucket.items():

                # no loop on intermediate level
                # operation features to be shared across multiple scope sources.
                op_pkg_share = {
                    k: v
                    for k, v in op_pkg.items()
                    if not k.startswith("scope_")}

                # operation params to collect for multiple indices
                operation_params_ref_groups = graph_selector.collect_operation_parameter_reference_lists(op_pkg['operation_params'])
                operation_params_ref_groups = {k: v[0] for k, v in operation_params_ref_groups.items() if v}
                
                operation_params_add_groups = {
                    key: value for key, value in op_pkg.get('operation_params', {}).items() if key.startswith("params")
                    }
                
                for order_index, s_source in enumerate(op_pkg['scope_sources_ordered'], start=1):
                    
                    # bottom loop level: source nodes within the scope
                    operations_per_rule_clause_per_source = defaultdict(dict)
                    operations_per_rule_clause_per_source.update({'metadata': op_pkg_share})
                    scope_nodes_by_order = op_pkg['scope_nodes'].get(s_source) or {}
                    
                    for k_rvt, k_g in operation_params_ref_groups.items():
                    
                        param_nodes = scope_nodes_by_order.get(k_g) or None
                        operations_per_rule_clause_per_source[k_rvt] = param_nodes
                        operations_per_rule_clause_per_source.update(operation_params_add_groups)
                    
                    # When the second_iter_key yields no results, we will use the retrieve method.
                    if operations_per_rule_clause_per_source[op_pkg['second_iter_key']] is None:

                        # second_iter_key has no results, we need to find candidates somewhere else.
                        node_type_second_iter_key = op_pkg['operation_params'][op_pkg['second_iter_key']]
                        
                        # first find in the same building storey
                        node_candidates = graph_selector.scope_selector_buildingstorey(
                            self.graph_builder.graph,
                            input_obj_space=s_source,
                            verbose=False,
                            out_node_type=node_type_second_iter_key,
                        )

                        # if not found, find in the whole building
                        if not node_candidates:
                            node_candidates = graph_selector.scope_selector_building(
                                self.graph_builder.graph,
                                input_obj_space=s_source,
                                verbose=False,
                                out_node_type=node_type_second_iter_key,
                            )

                        # # --------------------------------- SIMP --------------------------------
                        # Revit Stairs are only placed in the lower levels, thus manual simplification.
                        if node_type_second_iter_key == 'stair' and len(node_candidates) > 2:
                            node_candidates = self.topfloor_stair_elementids
                            if verbose:
                                print(f"[fuzzy operation - INFO] take only the STAIR from the top floor due to Revit Group Repetitions.")
                            
                        # # --------------------------------- SIMP --------------------------------
                        operations_per_rule_clause_per_source[op_pkg['second_iter_key']]= node_candidates
                    
                    else:
                        pass

                    operations_per_rule_clause.append(operations_per_rule_clause_per_source)
                    
                    # bottom loop end
                # no loop on intermediate level
            
            self.all_operations[k_rule_clause] = operations_per_rule_clause
        
        # ==================================================
        # Part 3: Fix ambiguous / empty reference IDs for CREATE operations.
        # If the second_iter_key candidate list has != 1 element, replace with the fixed fallback.
        for k_rule_clause, op_list in self.all_operations.items():

            for op in op_list:
                meta = op.get('metadata', {})
                op_type = meta.get('operation_type', '')
                parts = [p.strip() for p in op_type.split(',')]
                if len(parts) < 2 or parts[-1] != 'CREATE':
                    continue
                component = parts[0]  # e.g. 'STAIR', 'DOOR', 'WINDOW', 'RAMP'
                if component not in self.component_fallback_ids:
                    continue
                second_iter_key = meta.get('second_iter_key')
                if not second_iter_key:
                    continue
                candidates = op.get(second_iter_key)
                if not candidates or len(candidates) > 1:
                    fallback = self.component_fallback_ids[component]
                    if fallback is not None:
                        op[second_iter_key] = [fallback]
                        if verbose:
                            print(f"[fuzzy operation - FIX] {k_rule_clause}: {op_type} -> {second_iter_key} set to fallback [{fallback}]")
                    else:
                        if verbose:
                            print(f"[fuzzy operation - WARN] {k_rule_clause}: {op_type} -> {second_iter_key} is ambiguous/empty, no fallback set.")

        # Debug print after Part 3 (reflects any fallback fixes applied)
        for k_rule_clause, op_list in self.all_operations.items():
            print(f"[INFO] Rule clause {k_rule_clause} | {len(op_list)} operations.")
            print("*" * 80)
            if verbose:
                for _i, _op in enumerate(op_list):
                    _meta = _op.get('metadata', {})
                    print(f"  Operation [{_i}] | localized_issue={_meta.get('localized_issue')} | operation_type={_meta.get('operation_type')} | hierarchy={_meta.get('operation_hierarchy')}")
                    for _k, _v in _op.items():
                        if _k in ('priority', 'metadata'):
                            continue
                        print(f"    {_k}: {_v}")

        # writeout - > operations_fuzzy.json
        self._export_current_operations_json(operations_tag=operations_tag)

    # ==================================================
    # functional module for operation inter_specific..
    def _ordered_keys_by_op_params(
        self, meta):
        """
        Determine the intended order of reference keys (ref_*) and parameter keys (params_).

        Args:
            meta (dict): Metadata dictionary containing at least "operation_params".
                        Example:
                        {
                            "operation_params": {
                                "ref_stair_id": "stair",
                                "ref_room_id": "space",
                                "params_stair_modify": [0, 1]
                            }
                        }

        Returns:
            tuple:
                - ref_keys (list of str): Keys from operation_params starting with "ref_"
                - param_keys (list of str): Keys from operation_params starting with "params_"
        """
        op_params = meta.get("operation_params") or {}
        ordered_all = list(op_params.keys())
        ref_keys = [k for k in ordered_all if k.startswith("ref_")]
        param_keys = [k for k in ordered_all if k.startswith("params_")]
        return ref_keys, param_keys
    
    def _expand_params_over_combos(
        self, ref_combos, fuzzy_params, meta):
        """
        Cross product expansion of operation parameters over given reference combinations.

        Args:
            ref_combos (list of dict): List of reference-only combinations.
                                    Example: [{"ref_room_id": "2686026", "ref_stair_id": "2684067"}]
            fuzzy_params (dict): Dictionary of params_* keys with values (lists or scalars).
                                Example: {"params_stair_modify": [0, 1]}
            meta (dict): Metadata with 'operation_params' to preserve key order.

        Returns:
            list of dict: Expanded items where each element has the form:
                        {"params": {ref_*: ..., params_*: ...}}
                        Example:
                        {
                            "params": {
                                "ref_room_id": "2686026",
                                "ref_stair_id": "2684067",
                                "params_stair_modify": 1
                            }
                        }
        """
        _, params_order = self._ordered_keys_by_op_params(meta)
        if not params_order:
            return [({"params": c}) for c in ref_combos]

        param_value_lists = []
        for pk in params_order:
            param_value_lists.append(value_to_list(fuzzy_params.get(pk)))

        expanded = []
        for c in ref_combos:
            if any(len(vs) == 0 for vs in param_value_lists):
                continue
            for tpl in product(*param_value_lists):
                p = {}
                for i, pk in enumerate(params_order):
                    p[pk] = tpl[i]
                expanded.append({"params": dict(c, **p)})
        return expanded

    def _finalize_op_dicts(
        self, expanded_items, meta):
        """
        Convert expanded ref/param combinations into final operation dicts.

        Args:
            expanded_items (list of dict): List with {"params": {...}} produced by _expand_params_over_combos().
                                        Example:
                                        {
                                            "params": {
                                                "ref_room_id": "2686026",
                                                "ref_stair_id": "2684067",
                                                "params_stair_modify": 1
                                            }
                                        }
            meta (dict): Metadata containing 'operation_type' and 'operation_params'.

        Returns:
            list of dict: Finalized operations with component_category, change_operation,
                        and params.
                        Example:
                        {
                            "component_category": "STAIR",
                            "change_operation": "MODIFY",
                            "params": {
                                "ref_room_id": "2686026",
                                "ref_stair_id": "2684067",
                                "params_stair_modify": 1
                            }
                        }
        """
        component_category, change_operation = parse_operation_type(meta.get("operation_type"))
        final_list = []
        for it in expanded_items:
            params_all = it.get("params", {})
            op_params_decl = meta.get("operation_params") or {}
            ordered_keys = list(op_params_decl.keys()) if op_params_decl else sorted(params_all.keys())
            clean_params = {}
            for k in ordered_keys:
                if k in params_all:
                    clean_params[k] = params_all[k]
            final_list.append({
                "component_category": component_category,
                "change_operation": change_operation,
                "params": clean_params
            })
        return final_list

    def _operation_validation_via_wall_related_discard_mechanisms(
        self,
        combos,
        operation_type=None):

        if not operation_type:
            raise ValueError("operation_type is required for wall discard mechanisms.")

        ids_combos_to_drop = set()
        for i, dict_c in enumerate(combos):

            v_wall = dict_c.get('ref_wall_id')
            graph_v_wall = self.graph_builder.graph.nodes[v_wall] if v_wall else None
            # ------------------------------------------------------------------------------------
            # WALL: exclude wall operations on walls labeled as 'ExternalWall'.
            if 'WALL' in operation_type:
                
                excl = self.exclusion_wall_for_wall
                is_excluded = graph_v_wall and any(
                    graph_v_wall.get(k) in vals
                    for k, vals in excl.items()
                )
                if is_excluded:
                    ids_combos_to_drop.add(i)
                    self.count_discard_by_mechanism_wall_against_ext_wall += 1
                    continue
            
            # ------------------------------------------------------------------------------------
            # DOOR: exclude door operations on walls labeled as 'ExternalWall'.
            if 'DOOR' in operation_type:

                excl = self.exclusion_wall_for_door
                is_excluded = graph_v_wall and any(
                    graph_v_wall.get(k) in vals
                    for k, vals in excl.items()
                )
                if is_excluded:
                    ids_combos_to_drop.add(i)
                    self.count_discard_by_mechanism_door_against_ext_wall += 1
                    continue

            # ------------------------------------------------------------------------------------
            # WINDOW: include window operations only on walls labeled as 'ExternalWall'.
            if 'WINDOW' in operation_type:

                incl = self.inclusion_wall_for_window
                is_included = graph_v_wall and any(
                    graph_v_wall.get(k) in vals
                    for k, vals in incl.items()
                )
                if not is_included:
                    ids_combos_to_drop.add(i)
                    self.count_discard_by_mechanism_window_against_ext_wall += 1
                    continue

        # drop the invalid combos.
        combos = [v for i, v in enumerate(combos) if i not in ids_combos_to_drop]

        return combos

    def _operation_validation_via_stair_related_discard_mechanisms(
        self,
        combos,
        op_type=None):

        graph_selector = self.graph_builder.selector
        ids_combos_to_drop = set()
        for i, dict_c in enumerate(combos):

            v_stair = dict_c.get('ref_stair_id')
            v_space = dict_c.get('ref_room_id')
            v_wall = dict_c.get('ref_wall_id')

            graph_v_stair = self.graph_builder.graph.nodes[v_stair] if v_stair else None
            stair_dimensions = graph_v_stair.get('horizontal_dimensions', {})

            # ------------------------------------------------------------------------------------
            # validity check: for space width vs stair dimensions - skip because of the too small space.
            graph_v_sapce = self.graph_builder.graph.nodes[v_space] if v_space else None
            space_width = graph_v_sapce.get('width', None)
            if space_width and stair_dimensions:
                if max(stair_dimensions) > space_width:
                    ids_combos_to_drop.add(i)
                    self.count_discard_by_mechanism_stair_against_narrow_space += 1
                    continue

            # ------------------------------------------------------------------------------------
            # validity check: retrieval fo the space_org.
            v_space_org = graph_selector.from_element_to_element_by_e(
                self.graph_builder.graph,
                e_types=['spatial_containment', 'space-stair'],
                element_id=v_stair,)
            combos[i]['ref_org_room_id'] = v_space_org[0] if v_space_org  else None

        # drop the invalid combos.
        combos =  [v for i, v in enumerate(combos) if i not in ids_combos_to_drop]

        return combos

    def operators_to_operations_inter_specific(self, add_metadata=True):
        """
        Build finalized operation combinations from fuzzy refs/params using metadata.
        """
        operations_tag = 'inter-specific'

        # ==================================================
        # initialize sink and reinitialize self.all_operations
        sink = []
        tempo_operations = copy.deepcopy(self.all_operations)
        self.all_operations = {}

        # iterate over rule clauses
        for k_rule_clause, op_items in tempo_operations.items():

            for op_item in op_items:

                metadata = op_item.get("metadata", {}) or {}

                # split current item into fuzzy refs/params (kept inline per your preference)
                fuzzy_refs = {k: v for k, v in op_item.items() if k.startswith("ref_")}
                fuzzy_params = {k: v for k, v in op_item.items() if k.startswith("params_")}

                str_org_here = False
                str_org = 'ref_org_'
                for fuzzy_ref_k in fuzzy_refs.keys():
                    if fuzzy_ref_k.startswith(str_org):
                        fuzzy_refs[fuzzy_ref_k] = None
                        str_org_here = True

                # --------------------------------------------------
                # 0) prechecks.
                fk, sk = metadata.get('first_iter_key'), metadata.get('second_iter_key')
                if fk and not value_to_list(fuzzy_refs.get(fk)):
                    print("[INFO] rule {}, missing first_iter_key {} nodes.".format(k_rule_clause, fk))
                if sk and not value_to_list(fuzzy_refs.get(sk)):
                    print("[INFO] rule {}, hierarchy {}, missing second_iter_key {} nodes.".format(
                        k_rule_clause, metadata.get('operation_hierarchy'), sk))

                # ---------- INLINE: build ref combinations ----------
                # 1) decide order
                refs_order = sorted(fuzzy_refs.keys())

                def _values_for_ref_key(k, refs_dict):
                    vals = refs_dict.get(k)
                    # For ref_org_* allow placeholder [None] so combos survive;
                    if vals is None and k.startswith("ref_org_"):
                        return [None]
                    return value_to_list(vals)

                # 2) collect value lists (following the order)
                # Sort each node-id list so the cartesian product order is deterministic regardless of graph-traversal return order.
                value_lists = [
                    sorted(_values_for_ref_key(k, fuzzy_refs), key=str)
                    for k in refs_order
                ]

                non_org_empty = any(len(vs) == 0 for k, vs in zip(refs_order, value_lists) if not k.startswith(str_org))
                # Only consider non-org keys for "empty kills the product"

                if non_org_empty:
                    print("[WARNING] rule {}, missing non-org ref keys, skipping.".format(k_rule_clause))
                    continue

                # 3) cartesian product
                base_combos = [dict(zip(refs_order, tpl)) for tpl in product(*value_lists)]

                # 4) filter by discard mechanisms related to stairs and external walls.
                filtered_combos = base_combos
                op_type = metadata.get("operation_type", "")
                
                if op_type:
                
                    if 'STAIR' in op_type:
                        filtered_combos = self._operation_validation_via_stair_related_discard_mechanisms(base_combos, op_type)
                
                    elif 'DOOR' in op_type or 'WINDOW' in op_type or 'WALL' in op_type:
                        filtered_combos = self._operation_validation_via_wall_related_discard_mechanisms(base_combos, op_type)
                    
                    elif 'RAMP' in op_type:    
                        for combo in filtered_combos:
                            combo['ref_org_room_id'] = '2654707'
                            combo['ref_org_wall_id'] = '2739725'
                # ----------------------------------------------------
                # expand params over ref combos
                expanded = self._expand_params_over_combos(filtered_combos, fuzzy_params, metadata)
                finalized = self._finalize_op_dicts(expanded, metadata)
                
                # attach metadata again for latent organization.
                if add_metadata:
                    for op in finalized:
                        op.update({"metadata": metadata})

                # Dedupe across rule clauses: same physical op (category+operation+params) may
                # be produced by multiple k_rule_clause iterations. Instead of discarding the
                # duplicate, accumulate its clause into the surviving op's metadata list so no
                # clause association is silently lost before OperationArranger runs.
                seen_ops: Dict[tuple, Dict] = {}  # key_tuple -> surviving op in sink
                for d in finalized:
                    key_tuple = (
                        d.get("component_category"),
                        d.get("change_operation"),
                        tuple(sorted(d.get("params", {}).items()))
                    )
                    if key_tuple in seen_ops:
                        # Duplicate: accumulate k_rule_clause into the surviving op's clause list.
                        surviving_meta = seen_ops[key_tuple].get("metadata", {})
                        existing = surviving_meta.get("related_issue_clause", [])
                        if k_rule_clause and k_rule_clause not in existing:
                            existing.append(k_rule_clause)
                    else:
                        # First occurrence: give this op its own metadata copy so clause list
                        # mutations don't bleed into the shared metadata dict on other ops.
                        d = dict(d)
                        d["metadata"] = dict(d.get("metadata") or {})
                        clause_val = d["metadata"].get("related_issue_clause")
                        d["metadata"]["related_issue_clause"] = [clause_val] if clause_val else []
                        seen_ops[key_tuple] = d
                        sink.append(d)

        self.all_operations = sink
        print("[INFO] Finalized {} operations into tag '{}'.".format(len(sink), operations_tag))
        
        # --------------------------------------------------
        # summary of discard mechanisms.
        print("[INFO-Count] Discard Mechanism - {} combos (secondary parameters excluded) for wall operations via external wall check.".format(
            self.count_discard_by_mechanism_wall_against_ext_wall))
        print("[INFO-Count] Discard Mechanism - {} combos (secondary parameters excluded) for door operations via external wall check.".format(
            self.count_discard_by_mechanism_door_against_ext_wall))
        print("[INFO-Count] Discard Mechanism - {} combos (secondary parameters excluded) for window operations via external wall check.".format(
            self.count_discard_by_mechanism_window_against_ext_wall))
        print("[INFO-Count] Discard Mechanism - {} combos (secondary parameters excluded) for stair operations via space-stair dimension check.".format(
            self.count_discard_by_mechanism_stair_against_narrow_space))
        
        # writeout - > operations_specific.json
        self._export_current_operations_json(operations_tag=operations_tag)

    # ==================================================
    # functional module for operation enumeration..
    def operators_enumeration_preparation(self):
        arranger = OperationArranger()
        self.all_mgr_groups_operations = arranger.run(self.all_operations) # now still duplicated.

        # Group all candidate operations by clause_issue -> operation_type -> ref_room_id.
        db = self.all_mgr_groups_operations
        path_operations_grouped_by_space = os.path.join(self.output_dir, 'operations_final_all_by_clause_issue.json')

        grouped: Dict[Any, Dict[Any, Dict[str, List[Dict[str, Any]]]]] = {}

        for clause_issue in sorted(db.keys()):

            triple_map = db[clause_issue]
            if not isinstance(triple_map, dict):
                continue

            for triple_key in sorted(triple_map.keys()):
                op_list = triple_map[triple_key]
                if not isinstance(op_list, list) or not op_list:
                    continue

                if not (isinstance(triple_key, tuple) and len(triple_key) >= 2):
                    continue

                operation_type_key = triple_key[0]
                grouped.setdefault(clause_issue, {}).setdefault(operation_type_key, {})

                for op in op_list:
                    ref_room_id = op.get('params', {}).get('ref_room_id', '')
                    grouped[clause_issue][operation_type_key].setdefault(ref_room_id, []).append(op)

        with open(path_operations_grouped_by_space, 'w', encoding='utf-8') as f:
            json.dump(
                {str(ci): {str(ot): {str(rr): v for rr, v in sorted(by_room.items(), key=lambda x: str(x[0]))}
                           for ot, by_room in sorted(by_op.items(), key=lambda x: str(x[0]))}
                 for ci, by_op in sorted(grouped.items(), key=lambda x: str(x[0]))},
                f, indent=2, ensure_ascii=False)

        print("{}Update - operations_final_all_by_clause_issue{}, writing to {}".format(BLUE, RESET, path_operations_grouped_by_space))

        self.all_mgr_groups_operations_by_type_room = grouped

    # ==================================================
    def _sample_uids(
        self,
        sampling_mode: int,
        batch_size: int,
        mode: str = 'per_type',
    ) -> List[str]:
        """
        Sample UIDs from pool_clause_issue_operation_uids_by_type_room.

        mode='per_type' : sample batch_size per (clause_issue, operation_type),
                          pooling all ref_room_id buckets together first.
        mode='per_room' : sample batch_size per (clause_issue, operation_type, ref_room_id).

        Returns a deduplicated sorted list of UIDs.
        """

        if sampling_mode == 1:
            mode = 'per_type'
        elif sampling_mode == 2:
            mode = 'per_room'
        else:
            mode = None

        pool = self.all_mgr['pool_clause_issue_operation_uids_by_type_room']
        seen: set = set()
        results: List[str] = []

        for clause_issue in sorted(pool.keys(), key=lambda c: str(c)):
            for operation_type in sorted(pool[clause_issue].keys(), key=lambda t: str(t)):
                by_room = pool[clause_issue][operation_type]

                if mode == 'per_type':
                    combined = [uid for uids in by_room.values() for uid in uids]
                    buckets = [combined]
                elif mode == 'per_room':  # per_room
                    buckets = [by_room[rr] for rr in sorted(by_room.keys(), key=lambda v: str(v))]
                else:
                    raise ValueError(f"Invalid sampling mode: {mode}")
                
                for bucket in buckets:
                    if batch_size is None or batch_size >= len(bucket):
                        sampled = bucket
                    else:
                        bucket_sorted = sorted(bucket, key=lambda x: str(x))
                        random.seed(int(os.getenv("RANDOM_SEED", "2024")))
                        sampled = random.sample(bucket_sorted, batch_size)

                    for uid in sampled:
                        if uid not in seen:
                            seen.add(uid)
                            results.append(uid)

        return sorted(results)
    
    def _deduplicate_operations_to_uids(
        self,
        sampled_ops: List[Dict[str, Any]],
    ) -> List[str]:
        """
        Deduplicate UIDs across clauses and return a sorted list.
        """
        uid_by_opid = self.all_mgr["map_op_to_uid"]
        return sorted({uid_by_opid[id(op)] for op in sampled_ops if id(op) in uid_by_opid})
    
    def revision_operation_initialization(
        self,
        sampling_mode: int = 1,
        batch_size: int = None):
        """
        Initialize revision state with deterministic UIDs and selected operations.
        UIDs based only on operation content (v3).
        
        Args:
            batch_size: Maximum number of operations to initialize
            log_uids: Whether to log UIDs to file with timestamp
        """

        # # TODO: for getting all.
        # batch_size = None
        
        # ==================================
        # Set random seed for deterministic behavior
        random_seed = int(os.getenv("RANDOM_SEED", "2024"))
        random.seed(random_seed)
        
        # Create UID pool and mappings (using v3 - content-based only)
        self._setup_uid_pool_and_mappings()

        # Sample UIDs per (clause_issue, operation_type) bucket.
        ini_uids = self._sample_uids(sampling_mode=sampling_mode, batch_size=batch_size)
        
        # Update all_mgr states with UIDs
        self.all_mgr["ini"] = list(ini_uids)
        self.all_mgr["revision_in_progress"] = self.all_mgr["ini"]
        self.all_mgr["unseen"] = self.all_mgr["all_operation_uids"]
        
        # Writeout operations_final.json
        operations_tag = 'final'
        self.all_operations = {}
        self.all_operations = {
            uid: [self.all_mgr["map_uid_to_operation"][uid]] 
            for uid in self.all_mgr["revision_in_progress"]
        }

        self._export_current_operations_json(operations_tag=operations_tag)

    def _setup_uid_pool_and_mappings(self):
        """
        Create UID pool structure and mappings from hierarchical operations.
        UIDs are based ONLY on operation content, not on hierarchy.
        
        CONSISTENCY GUARANTEE: UIDs remain identical across runs if operation content is unchanged.
        This is achieved through deterministic sorting and hashing at every level.
        
        Returns:
            Tuple of (uid_by_opid, all_uids)
        """
        
        op_by_uid: Dict[str, Dict[str, Any]] = {}
        uid_by_opid: Dict[int, str] = {}
        all_uids: List[str] = []
        
        def _normalize_for_hashing(obj: Any) -> Any:
            """
            Recursively normalize objects to ensure deterministic hashing:
            CONSISTENCY CRITICAL: This function ensures that equivalent data structures always produce identical normalized output, regardless of original ordering.
            """
            if obj is None:
                return None
            elif isinstance(obj, bool):
                # CRITICAL: Check bool before int (bool is subclass of int in Python)
                return obj
            elif isinstance(obj, (int, float)):
                return obj
            elif isinstance(obj, str):
                return obj
            elif isinstance(obj, dict):
                # CONSISTENCY CRITICAL: Sort dictionary keys alphabetically
                # This ensures {"b": 2, "a": 1} and {"a": 1, "b": 2} produce identical results
                return {k: _normalize_for_hashing(v) for k, v in sorted(obj.items())}
            elif isinstance(obj, set):
                # CONSISTENCY CRITICAL: Sets have no inherent order in Python
                # Convert to list and sort to guarantee deterministic ordering
                normalized_items = [_normalize_for_hashing(item) for item in obj]
                return sorted(
                    normalized_items, 
                    key=lambda x: json.dumps(x, sort_keys=True, default=str) if isinstance(x, (dict, list)) else str(x)
                )
            elif isinstance(obj, (list, tuple)):
                # Lists/tuples preserve order, but normalize contents recursively
                return [_normalize_for_hashing(item) for item in obj]
            else:
                # Fallback: convert unknown types to string for consistent representation
                return str(obj)
        
        def _make_uid_from_operation(op: Dict[str, Any]) -> str:
            """
            Generate deterministic UID based ONLY on operation content.
            No hierarchy information (issue, priority, triple_key) is included.
            
            CONSISTENCY CRITICAL: UID depends only on operation content.
            Same operation = same UID, regardless of where it appears in hierarchy.
            """
            # STEP 1: Normalize the operation (sort keys, handle sets, etc.)
            # Exclude related_issue_clause: it is routing metadata added for sampling purposes,
            # not part of the operation's physical content. UIDs must remain clause-independent
            # so the same op sampled under different clauses always resolves to one UID.
            op_for_hashing = {k: v for k, v in op.items() if k != "related_issue_clause"}
            normalized_op = _normalize_for_hashing(op_for_hashing)
            
            # STEP 2: Convert to stable JSON string
            # CONSISTENCY CRITICAL: Fixed parameters ensure identical serialization
            # - sort_keys=True: Dictionary keys always in alphabetical order
            # - ensure_ascii=False: Unicode characters preserved consistently
            # - separators=(',', ':'): No whitespace variations (no spaces after : or ,)
            # - default=str: Unknown types converted to string consistently
            json_str = json.dumps(
                normalized_op,
                sort_keys=True,
                ensure_ascii=False,
                separators=(',', ':'),
                default=str
            )
            
            # STEP 3: Hash the JSON string
            # SHA256 is deterministic: same input always produces same hash
            # Take first 12 characters for shorter UIDs while maintaining uniqueness
            return hashlib.sha256(json_str.encode("utf-8")).hexdigest()[:12]
        
        uid_pool_operation_revision = {}
        
        # CONSISTENCY CRITICAL: Sort issues alphabetically
        # This ensures iteration order is deterministic across runs
        for issue in sorted(self.all_mgr_groups_operations.keys()):

            triple_map = self.all_mgr_groups_operations[issue]
            if not isinstance(triple_map, dict):
                continue

            uid_pool_operation_revision[issue] = {}

            # CONSISTENCY CRITICAL: Sort triple_keys using their JSON representation
            # Complex keys (tuples with nested data) need stable comparison method
            # Using JSON ensures consistent ordering even for complex structures
            sorted_triple_keys = sorted(
                triple_map.keys(),
                key=lambda x: json.dumps(_normalize_for_hashing(x), sort_keys=True, default=str)
            )

            for triple_key in sorted_triple_keys:
                op_list = triple_map[triple_key]
                if not isinstance(op_list, list):
                    continue

                uid_pool_operation_revision[issue][triple_key] = []

                # Process each operation, sorted by content for a stable traversal order.
                # UID values themselves are content-based and unaffected by this sort;
                # sorting here only ensures all_uids and uid_pool are built in the same
                # sequence across runs, keeping final JSON key order deterministic.
                for op in sorted(
                    op_list,
                    key=lambda o: json.dumps(_normalize_for_hashing(o), sort_keys=True, default=str),
                ):
                    # CONSISTENCY KEY POINT: UID generation uses ONLY operation content
                    # Hierarchy information (issue, triple_key) is NOT included
                    # This means the same operation gets the same UID regardless of location
                    uid = _make_uid_from_operation(op)

                    # Store mappings for quick lookups
                    op_by_uid[uid] = op
                    uid_by_opid[id(op)] = uid
                    
                    # ==============================================================================
                    # CONSISTENCY: Handle duplicate operations gracefully
                    # If same operation appears multiple times, only add UID once to all_uids
                    # But it will appear multiple times in uid_pool (preserving hierarchy)
                    if uid not in all_uids:
                        all_uids.append(uid) # duplications are avoided.

                    uid_pool_operation_revision[issue][triple_key].append(uid)
        
        # Build uid-parallel of all_clusters_sampling: same structure but ops replaced by UIDs.
        uid_pool_operation_revision_by_type_room = {
            ci: {
                ot: {
                    rr: [uid_by_opid[id(op)] for op in ops if id(op) in uid_by_opid]
                    for rr, ops in by_room.items()
                }
                for ot, by_room in by_op.items()
            }
            for ci, by_op in self.all_mgr_groups_operations_by_type_room.items()
        }

        # Store all data structures in manager
        self.all_mgr.update({
            "pool_clause_issue_operations": self.all_mgr_groups_operations,                                 # clause_issue -> operations
            "pool_clause_issue_operations_by_type_room": self.all_mgr_groups_operations_by_type_room,       # clause_issue -> operation_type -> room_id -> [ops]
            "pool_clause_issue_operation_uids": uid_pool_operation_revision,                                # clause_issue -> operation uids
            "pool_clause_issue_operation_uids_by_type_room": uid_pool_operation_revision_by_type_room,      # clause_issue -> operation_type -> room_id -> [uids]
            "map_uid_to_operation": op_by_uid,                                                              # operation uids -> operation
            "map_op_to_uid": uid_by_opid,                                                                   # id(operation) -> operation uids
            "all_operation_uids": all_uids,                                                                 # all operation uids
            "ini": [],                                                                                      # Initial batch (empty at start)
            "seen": [],                                                                                     # Reviewed operations
            "unseen": [],                                                                                   # Not yet reviewed
            "revision_in_progress": [],                                                                     # Currently being revised
            "database-accept": {k: [] for k in self.op_manage_map.keys()},                                  # Accepted ops by category
            "database-reject": {k: [] for k in self.op_manage_map.keys()},                                  # Rejected ops by category
            "database-accept-per-issue": defaultdict(list),                                                 # Accepted ops grouped by issue
            "database-accept-per-round-issue": defaultdict(lambda: defaultdict(list)),                       # Accepted ops grouped by issue
        })
    
    # ==================================================================================================================================================================
    # ==================================================================================================================================================================
    # ========================================================================== revision mgr ==========================================================================

    # revision_processing function 1
    def _process_revision_decisions(
        self, decisions: Dict[str, Any]):
        """
        Process user decisions and update manager status (seen, database-accept, database-reject).
        """
        if self.all_mgr is None:
            print(f"{RED}[ERROR-mgr_revision_analysis]{RESET} revision_mgr_analysis_update called before revision_initialization.")
            return {}

        print(f"{BLUE}[INFO-mgr_revision_analysis]{RESET} mgr before analysis updated: {len(self.all_mgr['seen'])} seen, {len(self.all_mgr['unseen'])} unseen, {len(self.all_mgr['revision_in_progress'])} in progress.")

        info_uids_in_revision = {}

        for uid, v_decisions in decisions.items():
            # Mark UID as seen
            self.all_mgr["seen"].append(uid)
            
            # ACCEPT/REJECT -> database-accept/database-reject 
            if v_decisions['all'] == 'ACCEPT':

                [self.all_mgr["database-accept"][key].append(uid) 
                    for key, value in v_decisions.items() 
                    if key != 'all' and str(value).lower().startswith('accept') and key in self.all_mgr["database-accept"]]
                
                [self.all_mgr["database-accept"][key].append(uid)
                 for key, value in v_decisions.items()
                 if (key != 'all' and
                     str(value).lower().startswith('accept') and 
                     key in self.all_mgr["database-accept"] and
                     uid not in self.all_mgr["database-accept"][key])]
                
            elif v_decisions['all'] == 'REJECT':
            
                [self.all_mgr["database-reject"][key].append(uid)
                 for key, value in v_decisions.items()
                 if key != 'all' and
                    str(value).lower().startswith('reject') and 
                    key in self.all_mgr["database-reject"] and
                    uid not in self.all_mgr["database-reject"][key]]
            
            # else, need REVISION
            # with priority manually predefined.
            else:
                decisions_per_clause = {k: v for k, v in v_decisions.items() if k != 'all'}

                clause_accept = [k for k, v in decisions_per_clause.items() if v == 'accept-resolve']
                clause_better = [k for k, v in decisions_per_clause.items() if v == 'revise-better']
                clause_unchange = [k for k, v in decisions_per_clause.items() if v == 'exempt-unchanged']
                clause_worse = [k for k, v in decisions_per_clause.items() if v == 'revise-worse']
                
                info_uids_in_revision[uid] = {
                    "clause_accept": clause_accept,
                    "clause_better": clause_better,
                    "clause_unchange": clause_unchange,
                    "clause_worse": clause_worse,
                }

        return info_uids_in_revision

    def auto_update_mgr_revision_analysis(
        self,
        revision_round,
        decision_results,
        tracking_test_name: str,
        react_batch_size: int = 2,
        min_accept_issue: int = 3,
        ablate_react: bool = False,
        ):
        """
        Main function for automatic manager revision analysis.
        Processes decisions and updates operations accordingly.
        """
        # Set up tracking path for this revision round
        if tracking_test_name:
            revision_tracking_path = os.path.join(get_project_root(), 'res', 'engines', tracking_test_name)

        # Process decisions and get revision information
        solutions_per_clause_issue = decision_results.get('solutions_per_clause_issue', {})
        clause_issue_for_revision = defaultdict(int)
        for clause_issue, clause_issue_solutions in solutions_per_clause_issue.items():

            self.all_mgr["database-accept-per-issue"][clause_issue].extend(clause_issue_solutions)
            if self.all_mgr["database-accept-per-issue"][clause_issue] and len(self.all_mgr["database-accept-per-issue"][clause_issue]) >= min_accept_issue:
                print(f"{GREEN}[INFO-Per-Round]{RESET} | | {BLUE}{clause_issue}{RESET} | | has {GREEN}{len(clause_issue_solutions)}{RESET} accepted operations.")
            else:
                count_of_missing_solution = min_accept_issue - len(self.all_mgr["database-accept-per-issue"].get(clause_issue, []))
                clause_issue_for_revision[clause_issue] = count_of_missing_solution
                print(f"{RED}[INFO-Per-Round]{RESET} | | {BLUE}{clause_issue}{RESET} | | needs at least {RED}{count_of_missing_solution}{RESET} more accepted operations to meet the criterion for completion.")

        # Catch issues that had zero solutions this round — they won't appear in solutions_per_clause_issue
        # but still need to be flagged if they haven't met the acceptance threshold.
        for clause_issue in self.all_mgr['pool_clause_issue_operation_uids']:
            if clause_issue in solutions_per_clause_issue:
                continue  # already handled above
            accepted_count = len(self.all_mgr["database-accept-per-issue"].get(clause_issue, []))
            if accepted_count < min_accept_issue:
                count_of_missing_solution = min_accept_issue - accepted_count
                clause_issue_for_revision[clause_issue] = count_of_missing_solution
                print(f"{RED}[INFO-Per-Round]{RESET} | | {BLUE}{clause_issue}{RESET} | | no solutions found this round, needs at least {RED}{count_of_missing_solution}{RESET} more accepted operations.")

        # Summary of the database (all known issues, including those with zero accepted ops):
        for clause_issue in self.all_mgr['pool_clause_issue_operation_uids']:
            accepted_uids = self.all_mgr["database-accept-per-issue"].get(clause_issue, [])
            print(f"{YELLOW}[INFO-Summary]{RESET} Clause Issue: {BLUE}{clause_issue}{RESET}, Accepted UIDs: {YELLOW}{len(accepted_uids)}")

        # Rrecord the acceptance information within the database per round.
        self.all_mgr["database-accept-per-round-issue"][revision_round].update(solutions_per_clause_issue)
        # Update the Seen and Unseen data 
        self.all_mgr['seen'] = self.all_mgr['seen'] + self.all_mgr['revision_in_progress']
        self.all_mgr['unseen'] = sorted([uid for uid in self.all_mgr['unseen'] if uid not in self.all_mgr['seen']])
        # Get ready for reinitialization
        self.all_mgr['revision_in_progress'] = []
        
        # ============================================================
        # Preparation for the react step
        # if not clause_issue_for_revision or not self.all_mgr['unseen']:
        #     return "done" if not clause_issue_for_revision else "exhausted"
        all_react_data = {}
        all_uids_to_revise = decision_results.get('overall_planning_result', {}).get('REVISE',[])
        for clause_issue, count_of_missing_solution in clause_issue_for_revision.items():
            
            # per clause_issue
            uids_in_clause_issue = {uid for uids_list in self.all_mgr['pool_clause_issue_operation_uids'][clause_issue].values() for uid in uids_list}
            uids_to_revise = [uid for uid in all_uids_to_revise if uid in uids_in_clause_issue]
            uids_accepted = self.all_mgr["database-accept-per-issue"][clause_issue]
            
            uids_pool = []
            for uid in uids_in_clause_issue:
                if uid not in self.all_mgr['seen']:
                    uids_pool.append(uid)

            # Build uid -> triple_key reverse lookup for similarity value construction.
            # triple_key = (op_type, x_val, y_val) — matches _parse_operation_value's value[2].
            uid_to_triple_key = {}
            for triple_key, uids_list in self.all_mgr['pool_clause_issue_operation_uids'][clause_issue].items():
                for uid in uids_list:
                    uid_to_triple_key[uid] = triple_key

            def _make_op_value(uid):
                return [clause_issue, uid_to_triple_key.get(uid)]

            react_data_per_clause_issue = {
                'pool': {uid: _make_op_value(uid) for uid in uids_pool},
                'count': count_of_missing_solution,
                'revise': uids_to_revise,
                'accept': uids_accepted,
                'both': {uid: _make_op_value(uid) for uid in uids_to_revise + uids_accepted},
                }

            all_react_data[clause_issue] = react_data_per_clause_issue 
        # ============================================================

        # ==============================================================================================
        all_react_results = react_operation(
            revision_round=revision_round,
            output_directory=revision_tracking_path,
            all_react_data=all_react_data,
            top_k=react_batch_size,
            ablate_react=ablate_react) #ABLATION

        # Extract the new uids to see.
        all_new_uids_tosee = {}
        for clause_issue, react_results_per_clause_issue in all_react_results.items():
            all_new_uids_tosee_per_clause_issue = []
            for old_uid, group_lst in react_results_per_clause_issue.items():
                new_uids_tosee = [item[0] for item in group_lst]  # Extract only the UIDs
                all_new_uids_tosee_per_clause_issue.extend(new_uids_tosee)
            all_new_uids_tosee_per_clause_issue = list(set(all_new_uids_tosee_per_clause_issue))
            all_new_uids_tosee[clause_issue] = all_new_uids_tosee_per_clause_issue

        all_new_uids_tosee_lst = sorted(list(set([uid for sublist in all_new_uids_tosee.values() for uid in sublist])))
        self.all_mgr["revision_in_progress"] = sorted(all_new_uids_tosee_lst)

        self.all_operations = {}
        operations_tag = 'final'

        # log the react after the new list of uids are generated.
        all_react_results['react'] = all_new_uids_tosee_lst
        _save_revision_log(
            revision_round=revision_round,
            relationships=all_react_results, 
            output_directory=revision_tracking_path,
            log_type='react')
        
        # UID as Key
        self.all_operations = {uid: [self.all_mgr["map_uid_to_operation"][uid]] for uid in self.all_mgr["revision_in_progress"]}
        self._export_current_operations_json(operations_tag=operations_tag)

        # ============================================================
        # Force to end.
        all_initial_clause_issues_resolved_with_enough_solutions = all(
            len(accepted) >= min_accept_issue
            for accepted in self.all_mgr["database-accept-per-issue"].values()
        )

        if all_initial_clause_issues_resolved_with_enough_solutions:
            print(f"{GREEN}[INFO-mgr_revision_analysis]{RESET} All issues found their solutions.")
            return "done"

        elif not self.all_mgr['unseen']:
            print(f"{RED}[INFO-mgr_revision_analysis]{RESET} No unseen operations left for revision.")
            return "exhausted"

        else:
            print(f"{BLUE}[INFO-mgr_revision_analysis]{RESET} Game continues...")
            return "continue"
        # ============================================================

