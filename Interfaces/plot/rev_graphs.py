"""
Unified module for plan-react graph: data structures, visualization, and analysis.

This module provides:
- Data structures for representing plan-to-react graph connections
- Graph building from log files with save_index.json validation
- Enhanced visualization functions with improved layouts
- Analysis and exploration tools
- Error handling and logging capabilities

Author: Improved version with systematic enhancements
Version: 2.1 - Restructured for better organization
"""

# ============================================================================
# Imports
# ============================================================================

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
import json
import os
import sys
from pathlib import Path
import io as _io
from PIL import Image as _PILImage
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import Rectangle
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
import numpy as np
from collections import defaultdict
import logging

# Add project root to Python path if not already there
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from Interfaces.utils import get_project_root
from config import get_project_config

# ============================================================================
# Logging Configuration
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# Constants and Configuration
# ============================================================================

class VisualizationTheme:
    """
    Centralized color scheme and styling configuration for graph visualization.
    
    This class serves as a configuration container that defines:
    - Color mappings for different decision types (ACCEPT, REJECT, REVISE, etc.)
    - Layout dimensions for nodes and spacing between elements
    - Visual properties like transparency and border widths
    
    The theme ensures consistent visual representation across all graph visualizations,
    making it easy to modify the appearance by changing values in one place.
    """
    
    # Decision colors
    COLORS = {
        'ACCEPT': '#82e0aa',      # Green
        'REJECT': '#ff6b6b',      # Red
        'REVISE': '#5dade2',      # Blue
        'REACT': '#f39c12',       # Orange
        'UNKNOWN': "#828686",     # Gray
        'CASE_ALMOST': '#001f3f',    # Balck
        # 'CASE_HAPPY': '#001f3f',  # Orange
    }
    
    # Layout configuration
    STRIP_WIDTH = 0.35
    STRIP_HEIGHT = 0.79
    REACT_STRIP_WIDTH = 0.35
    REACT_STRIP_HEIGHT = 0.79
    GROUP_SPACING = 0.5
    ROUND_X_SPACING = 2.0

    # Auto-figsize scaling (inches)
    WIDTH_PER_ROUND  = 5    # horizontal inches allocated per round
    HEIGHT_PER_NODE  = 0.4  # vertical inches per node in the busiest round
    HEIGHT_PADDING   = 3    # extra inches for round labels + legend
    
    # Visual properties
    NODE_ALPHA = 0.9
    EDGE_ALPHA = 0.5
    BORDER_WIDTH = 0.8
    CASE_ALMOST_BORDER_WIDTH = 1.5
    # CASE_HAPPY_BORDER_WIDTH = 1.5
    
    @classmethod
    def get_color(cls, decision: str) -> str:
        """Get color for a decision type."""
        return cls.COLORS.get(decision, cls.COLORS['UNKNOWN'])

# ============================================================================
# Data Structures
# ============================================================================

class DecisionType(Enum):
    """Types of decisions made in the plan phase."""
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    REVISE = "REVISE"


class OperationType(Enum):
    """Types of operations per rule in the plan phase."""
    ACCEPT_RESOLVE = "accept-resolve"
    REJECT_NEWISSUE = "reject-newissue"
    REVISE_BETTER = "revise-better"
    REVISE_WORSE = "revise-worse"
    EXEMPT_UNCHANGED = "exempt-unchanged"


@dataclass
class RuleDecision:
    """Decision for a specific rule within a plan node."""
    rule_id: str
    operation: OperationType
    
    def __post_init__(self):
        if isinstance(self.operation, str):
            self.operation = OperationType(self.operation)


@dataclass
class PlanNode:
    """Represents a revision node in the plan phase."""
    uid: str
    round_number: int
    decisions_per_rule: Dict[str, RuleDecision] = field(default_factory=dict)
    overall_decision: Optional[DecisionType] = None
    accepted_for_issues: List[str] = field(default_factory=list)
    save_id: Optional[str] = None
    
    def __post_init__(self):
        if isinstance(self.overall_decision, str):
            self.overall_decision = DecisionType(self.overall_decision)
    
    @property
    def is_case_almost_acceptance(self) -> bool:
        """Check if node (NOT ACCEPT but in accepted_for_issues).
        the operation resolves at least one issue but is not overall ACCEPT."""
        return (self.overall_decision != DecisionType.ACCEPT and 
                len(self.accepted_for_issues) > 0)
    
    # @property
    # def is_case_happy(self) -> bool:
    #     """Check if node is CaseHappy (ACCEPT overall but has revise-better/revise-worse for some rules)."""
    #     if self.overall_decision != DecisionType.ACCEPT:
    #         return False
        
    #     for rule_decision in self.decisions_per_rule.values():
    #         if rule_decision.operation in [OperationType.REVISE_BETTER, OperationType.REVISE_WORSE]:
    #             return True
        
    #     return False
    
    @property
    def decision_value(self) -> str:
        """Get decision as string value for display and comparison."""
        return self.overall_decision.value if self.overall_decision else 'UNKNOWN'


@dataclass
class ReactNode:
    """Represents a revision node generated in the react phase."""
    uid: str
    round_number: int
    parent_uid: str


@dataclass
class PlanReactEdge:
    """Edge connecting a plan node to react-generated nodes."""
    from_plan_uid: str
    to_react_uids: List[str]
    round_number: int
    
    @property
    def branching_factor(self) -> int:
        """Get the number of children (react nodes) generated from this plan node."""
        return len(self.to_react_uids)


@dataclass
class RoundData:
    """Data for a single round with enhanced statistics."""
    round_number: int
    plan_nodes: Dict[str, PlanNode] = field(default_factory=dict)
    react_nodes: Dict[str, ReactNode] = field(default_factory=dict)
    edges: List[PlanReactEdge] = field(default_factory=list)
    save_id: Optional[str] = None
    operation_accepted_per_ini_rule_issue: Dict[str, List[str]] = field(default_factory=dict)
    
    @property
    def plan_node_count(self) -> int:
        return len(self.plan_nodes)
    
    @property
    def react_node_count(self) -> int:
        return len(self.react_nodes)
    
    @property
    def edge_count(self) -> int:
        return len(self.edges)
    
    @property
    def avg_branching_factor(self) -> float:
        if not self.edges:
            return 0.0
        total = sum(edge.branching_factor for edge in self.edges)
        return total / len(self.edges)
    
    def get_decision_distribution(self) -> Dict[str, int]:
        distribution = defaultdict(int)
        for node in self.plan_nodes.values():
            distribution[node.decision_value] += 1
        return dict(distribution)


@dataclass
class ValidationResult:
    """Results of consistency validation with enhanced reporting."""
    round_number: int
    save_id: str
    uids_in_progress: List[str]
    uids_in_logs: List[str]
    missing_in_logs: List[str]
    extra_in_logs: List[str]
    accepted_uids_valid: bool
    accepted_issues_validation: Dict[str, bool]
    
    @property
    def is_valid(self) -> bool:
        return (not self.missing_in_logs and 
                not self.extra_in_logs and 
                self.accepted_uids_valid)
    
    @property
    def consistency_score(self) -> float:
        total_checks = 3
        passed = sum([
            len(self.missing_in_logs) == 0,
            len(self.extra_in_logs) == 0,
            self.accepted_uids_valid
        ])
        return passed / total_checks

# ============================================================================
# Graph Class
# ============================================================================

class PlanReactGraph:
    """
    Graph structure representing the flow from plan decisions to react-generated revisions.
    
    This is the main container class that holds the entire plan-react graph structure.
    """
    
    def __init__(self):
        self.rounds: Dict[int, RoundData] = {}
        self.all_plan_nodes: Dict[str, PlanNode] = {}
        self.all_react_nodes: Dict[str, ReactNode] = {}
        self.all_edges: List[PlanReactEdge] = []
        self.save_index_data: Optional[Dict] = None
        self.validation_results: List[ValidationResult] = []
        
    def add_round(self, round_number: int, save_id: Optional[str] = None) -> RoundData:
        if round_number not in self.rounds:
            self.rounds[round_number] = RoundData(
                round_number=round_number, 
                save_id=save_id
            )
        return self.rounds[round_number]
    
    def add_plan_node(self, node: PlanNode) -> None:
        if node.uid in self.all_plan_nodes:
            logger.warning(f"Plan node {node.uid} already exists. Overwriting.")
        
        self.all_plan_nodes[node.uid] = node
        
        if node.round_number not in self.rounds:
            self.add_round(node.round_number, save_id=node.save_id)
        elif not self.rounds[node.round_number].save_id and node.save_id:
            self.rounds[node.round_number].save_id = node.save_id
            
        self.rounds[node.round_number].plan_nodes[node.uid] = node
    
    def add_edge(self, edge: PlanReactEdge) -> None:
        self.all_edges.append(edge)
        
        if edge.round_number not in self.rounds:
            self.add_round(edge.round_number)
            
        self.rounds[edge.round_number].edges.append(edge)
    
    def get_round_count(self) -> int:
        return len(self.rounds)
    
    def get_plan_nodes_for_round(self, round_number: int) -> Dict[str, PlanNode]:
        return self.rounds.get(round_number, RoundData(round_number)).plan_nodes
    
    def get_react_nodes_for_round(self, round_number: int) -> Dict[str, ReactNode]:
        return self.rounds.get(round_number, RoundData(round_number)).react_nodes
    
    def get_edges_for_round(self, round_number: int) -> List[PlanReactEdge]:
        return self.rounds.get(round_number, RoundData(round_number)).edges
    
    def get_children(self, plan_uid: str) -> List[str]:
        children = []
        for edge in self.all_edges:
            if edge.from_plan_uid == plan_uid:
                children.extend(edge.to_react_uids)
        return children
    
    def get_parent(self, react_uid: str) -> Optional[str]:
        node = self.all_react_nodes.get(react_uid)
        return node.parent_uid if node else None
    
    def get_round_for_uid(self, uid: str) -> Optional[int]:
        if uid in self.all_plan_nodes:
            return self.all_plan_nodes[uid].round_number
        if uid in self.all_react_nodes:
            return self.all_react_nodes[uid].round_number
        return None
    
    def get_node_type(self, uid: str) -> Optional[str]:
        if uid in self.all_plan_nodes:
            return 'plan'
        if uid in self.all_react_nodes:
            return 'react'
        return None
    
    def get_case_sad_nodes(self, round_number: Optional[int] = None) -> List[PlanNode]:
        nodes = self.all_plan_nodes.values()
        if round_number is not None:
            nodes = self.get_plan_nodes_for_round(round_number).values()
        return [node for node in nodes if node.is_case_almost_acceptance]
    
    # def get_case_happy_nodes(self, round_number: Optional[int] = None) -> List[PlanNode]:
    #     nodes = self.all_plan_nodes.values()
    #     if round_number is not None:
    #         nodes = self.get_plan_nodes_for_round(round_number).values()
    #     return [node for node in nodes if node.is_case_happy]
    
    def validate_consistency(
        self, 
        round_number: int, 
        save_id: str,
        uids_in_progress: List[str],
        operation_decision_per_rule: Dict[str, Dict],
        operation_accepted_per_ini_rule_issue: Dict[str, List[str]]
    ) -> ValidationResult:
        uids_in_logs = list(operation_decision_per_rule.keys())
        all_uids_set = set(uids_in_logs)
        uids_in_progress_set = set(uids_in_progress)
        
        missing_in_logs = list(uids_in_progress_set - all_uids_set)
        extra_in_logs = list(all_uids_set - uids_in_progress_set)
        
        accepted_uids_valid = True
        accepted_issues_validation = {}
        
        for issue_key, accepted_uids in operation_accepted_per_ini_rule_issue.items():
            accepted_set = set(accepted_uids)
            is_subset = accepted_set.issubset(all_uids_set)
            accepted_issues_validation[issue_key] = is_subset
            if not is_subset:
                accepted_uids_valid = False
        
        return ValidationResult(
            round_number=round_number,
            save_id=save_id,
            uids_in_progress=uids_in_progress,
            uids_in_logs=uids_in_logs,
            missing_in_logs=missing_in_logs,
            extra_in_logs=extra_in_logs,
            accepted_uids_valid=accepted_uids_valid,
            accepted_issues_validation=accepted_issues_validation
        )
    
    def to_dict(self) -> Dict:
        return {
            'rounds': {
                round_num: {
                    'round_number': round_num,
                    'save_id': round_data.save_id,
                    'statistics': {
                        'plan_nodes': round_data.plan_node_count,
                        'react_nodes': round_data.react_node_count,
                        'edges': round_data.edge_count,
                        'avg_branching': round_data.avg_branching_factor,
                        'decisions': round_data.get_decision_distribution()
                    },
                    'plan_nodes': {
                        uid: {
                            'uid': node.uid,
                            'round_number': node.round_number,
                            'decisions_per_rule': {
                                rule_id: {
                                    'rule_id': dec.rule_id,
                                    'operation': dec.operation.value
                                }
                                for rule_id, dec in node.decisions_per_rule.items()
                            },
                            'overall_decision': node.decision_value,
                            'accepted_for_issues': node.accepted_for_issues,
                            'is_case_almost_acceptance': node.is_case_almost_acceptance,
                            # 'is_case_happy': node.is_case_happy,
                            'save_id': node.save_id
                        }
                        for uid, node in round_data.plan_nodes.items()
                    },
                    'react_nodes': {
                        uid: {
                            'uid': node.uid,
                            'round_number': node.round_number,
                            'parent_uid': node.parent_uid
                        }
                        for uid, node in round_data.react_nodes.items()
                    },
                    'edges': [
                        {
                            'from_plan_uid': edge.from_plan_uid,
                            'to_react_uids': edge.to_react_uids,
                            'round_number': edge.round_number,
                            'branching_factor': edge.branching_factor
                        }
                        for edge in round_data.edges
                    ]
                }
                for round_num, round_data in self.rounds.items()
            },
            'statistics': {
                'total_rounds': self.get_round_count(),
                'total_plan_nodes': len(self.all_plan_nodes),
                'total_react_nodes': len(self.all_react_nodes),
                'total_edges': len(self.all_edges),
                'total_case_sad': len(self.get_case_sad_nodes())
                # 'total_case_happy': len(self.get_case_happy_nodes())
            },
            'validation_results': [
                {
                    'round_number': v.round_number,
                    'save_id': v.save_id,
                    'is_valid': v.is_valid,
                    'consistency_score': v.consistency_score,
                    'uids_in_progress_count': len(v.uids_in_progress),
                    'uids_in_logs_count': len(v.uids_in_logs),
                    'missing_in_logs': v.missing_in_logs,
                    'extra_in_logs': v.extra_in_logs,
                    'accepted_uids_valid': v.accepted_uids_valid
                }
                for v in self.validation_results
            ]
        }
    
    @classmethod
    def from_log_files(
        cls, 
        log_dir: Path, 
        validate: bool = True) -> 'PlanReactGraph':
        """Build a PlanReactGraph from save_index.json and log files."""
        graph = cls()
        
        try:
            # Load save_index.json
            save_index_file = log_dir / 'save_index.json'
            if not save_index_file.exists():
                raise FileNotFoundError(f"save_index.json not found in {log_dir}. This file is required.")
            
            with open(save_index_file, 'r', encoding='utf-8') as f:
                graph.save_index_data = json.load(f)
            logger.info("Loaded save_index.json successfully")
            
            saves = graph.save_index_data.get('saves', [])
            if not saves:
                raise ValueError("save_index.json contains no saves")
            
            # Determine which rounds have plan log files
            plan_files = sorted(log_dir.glob('logs_plan_*.json'))
            available_plan_rounds = set()
            for plan_file in plan_files:
                try:
                    round_num = int(plan_file.stem.split('_')[-1])
                    available_plan_rounds.add(round_num)
                except (ValueError, IndexError) as e:
                    logger.warning(f"Error parsing round from {plan_file}: {e}")
            
            # Determine which rounds have react log files
            react_files = sorted(log_dir.glob('logs_react_*.json'))
            available_react_rounds = set()
            for react_file in react_files:
                try:
                    round_num = int(react_file.stem.split('_')[-1])
                    available_react_rounds.add(round_num)
                except (ValueError, IndexError) as e:
                    logger.warning(f"Error parsing round from {react_file}: {e}")
            
            # Process all rounds from save_index
            num_rounds_to_process = len(saves) - 1 if len(saves) not in available_plan_rounds else len(saves)
            
            logger.info(f"Processing {num_rounds_to_process} rounds from save_index.json")
            logger.info(f"Available plan logs for rounds: {sorted(available_plan_rounds)}")
            logger.info(f"Available react logs for rounds: {sorted(available_react_rounds)}")
            
            # Process each round
            for round_num in range(1, num_rounds_to_process + 1):
                try:
                    graph._process_round_from_index(
                        round_num,
                        saves[round_num - 1],
                        log_dir,
                        has_plan_log=round_num in available_plan_rounds,
                        has_react_log=round_num in available_react_rounds,
                        validate=validate
                    )
                except Exception as e:
                    logger.error(f"Error processing round {round_num}: {e}")
                    continue
            
            logger.info(f"Graph built successfully with {graph.get_round_count()} rounds")
            logger.info(f"Total nodes created: {len(graph.all_plan_nodes)} plan, {len(graph.all_react_nodes)} react")
            return graph
            
        except Exception as e:
            logger.error(f"Error building graph from log files: {e}")
            raise
    
    def _process_round_from_index(
        self,
        round_num: int,
        save_info: Dict,
        log_dir: Path,
        has_plan_log: bool,
        has_react_log: bool,
        validate: bool
    ) -> None:
        """Process a single round using save_index as source of truth."""
        # Step 1: Extract basic information from save_index entry
        save_id = save_info.get('id', f'round_{round_num}')
        uids_in_progress = save_info.get('uids_in_progress', [])
        
        logger.info(f"Processing Round {round_num} ({save_id}): {len(uids_in_progress)} UIDs from save_index")
        
        # Step 2: Load decision labels from logs_plan if available
        decision_labels = {}
        accepted_for_issues_map = {}
        
        if has_plan_log:
            plan_file = log_dir / f'logs_plan_{round_num}.json'
            try:
                with open(plan_file, 'r', encoding='utf-8') as f:
                    plan_data = json.load(f)
                
                # Support both old format (operation_decision_per_rule) and new format
                # (single_planning_result + overall_planning_result)
                if 'operation_decision_per_rule' in plan_data:
                    operation_decisions = plan_data['operation_decision_per_rule']
                else:
                    _op_name_map = {
                        'accept':       'accept-resolve',
                        'exempt':       'exempt-unchanged',
                        'reject':       'reject-newissue',
                        'revise-better': 'revise-better',
                        'revise-worse':  'revise-worse',
                    }
                    _uid_to_decision = {}
                    for _dec, _uids in plan_data.get('overall_planning_result', {}).items():
                        for _uid in _uids:
                            _uid_to_decision[_uid] = _dec.upper()
                    operation_decisions = {}
                    for _uid, _rule_ops in plan_data.get('single_planning_result', {}).items():
                        _uid_dec = {}
                        for _op_key, _rules in _rule_ops.items():
                            _op_name = _op_name_map.get(_op_key, _op_key)
                            for _rule_id in _rules:
                                _uid_dec[_rule_id] = _op_name
                        _uid_dec['all'] = _uid_to_decision.get(_uid, 'REJECT')
                        operation_decisions[_uid] = _uid_dec

                operation_accepted = plan_data.get(
                    'operation_accepted_per_ini_rule_issue',
                    plan_data.get('solutions_per_clause_issue', {})
                )
                
                # Store operation_accepted_per_ini_rule_issue in round data
                round_data = self.add_round(round_num, save_id)
                round_data.operation_accepted_per_ini_rule_issue = operation_accepted
                
                # Extract decision labels
                for uid, decisions in operation_decisions.items():
                    decision_labels[uid] = decisions
                
                # Build map of which issues each UID is accepted for
                for issue_key, accepted_uids in operation_accepted.items():
                    for uid in accepted_uids:
                        if uid not in accepted_for_issues_map:
                            accepted_for_issues_map[uid] = []
                        accepted_for_issues_map[uid].append(issue_key)
                
                logger.info(f"  Loaded decision labels for {len(decision_labels)} UIDs from logs_plan_{round_num}")
                logger.info(f"  Loaded {len(operation_accepted)} issue-rule mappings from logs_plan_{round_num}")
                
                # Step 3: Perform validation if requested
                if validate:
                    validation = self.validate_consistency(
                        round_number=round_num,
                        save_id=save_id,
                        uids_in_progress=uids_in_progress,
                        operation_decision_per_rule=operation_decisions,
                        operation_accepted_per_ini_rule_issue=operation_accepted
                    )
                    self.validation_results.append(validation)
                    logger.info(f"  Validation score: {validation.consistency_score:.2%}")
                    
            except Exception as e:
                logger.error(f"  Error loading logs_plan_{round_num}.json: {e}")
        else:
            logger.warning(f"  No logs_plan_{round_num}.json found - nodes will have no decision labels")
            # Ensure round_data is created even without plan log
            round_data = self.add_round(round_num, save_id)
            round_data.operation_accepted_per_ini_rule_issue = {}
        
        # Step 4: Create plan nodes for ALL UIDs from save_index
        for uid in uids_in_progress:
            decisions_per_rule = {}
            overall_decision = None
            accepted_for_issues = accepted_for_issues_map.get(uid, [])
            
            if uid in decision_labels:
                decisions = decision_labels[uid]
                
                # Parse decisions per rule
                for rule_id, operation_str in decisions.items():
                    if rule_id != 'all':
                        try:
                            decisions_per_rule[rule_id] = RuleDecision(
                                rule_id=rule_id,
                                operation=OperationType(operation_str)
                            )
                        except ValueError:
                            logger.warning(f"  Invalid operation type '{operation_str}' for UID {uid}")
                
                # Get overall decision
                try:
                    overall_decision = DecisionType(decisions.get('all', 'REJECT'))
                except ValueError:
                    logger.warning(f"  Invalid decision type for UID {uid}, defaulting to REJECT")
                    overall_decision = DecisionType.REJECT
            else:
                logger.debug(f"  UID {uid} has no decision labels (not in logs_plan)")
                overall_decision = None
            
            # Create plan node
            plan_node = PlanNode(
                uid=uid,
                round_number=round_num,
                decisions_per_rule=decisions_per_rule,
                overall_decision=overall_decision,
                accepted_for_issues=accepted_for_issues,
                save_id=save_id
            )
            self.add_plan_node(plan_node)
        
        logger.info(f"  Created {len(uids_in_progress)} plan nodes")
        
        # Step 5: Load react relationships from logs_react if available
        if has_react_log:
            react_file = log_dir / f'logs_react_{round_num}.json'
            try:
                with open(react_file, 'r', encoding='utf-8') as f:
                    react_data = json.load(f)
                
                # New format: {issue_key: {plan_uid: [[react_uid, score, details], ...]}}
                # Aggregate react_uids per plan_uid across all issues
                plan_to_react = defaultdict(set)
                for issue_key, plan_map in react_data.items():
                    if not isinstance(plan_map, dict):
                        continue
                    for plan_uid, react_entries in plan_map.items():
                        for entry in react_entries:
                            plan_to_react[plan_uid].add(entry[0])

                total_react_nodes = 0
                for plan_uid, react_uid_set in plan_to_react.items():
                    if plan_uid not in self.all_plan_nodes:
                        logger.warning(f"  React edge references unknown plan UID: {plan_uid}")
                        continue

                    react_uids = list(react_uid_set)
                    edge = PlanReactEdge(
                        from_plan_uid=plan_uid,
                        to_react_uids=react_uids,
                        round_number=round_num
                    )
                    self.add_edge(edge)

                    for react_uid in react_uids:
                        react_node = ReactNode(
                            uid=react_uid,
                            round_number=round_num,
                            parent_uid=plan_uid
                        )
                        self.all_react_nodes[react_uid] = react_node
                        self.rounds[round_num].react_nodes[react_uid] = react_node
                        total_react_nodes += 1

                logger.info(f"  Created {total_react_nodes} react nodes and {len(plan_to_react)} edges from logs_react_{round_num}")
                
            except Exception as e:
                logger.error(f"  Error loading logs_react_{round_num}.json: {e}")
        else:
            logger.info(f"  No logs_react_{round_num}.json found - no react nodes for this round")

# ============================================================================
# Graph Visualization
# ============================================================================

class NodePositioner:
    """Helper class for calculating node positions in hierarchical layout."""
    
    def __init__(self, theme: VisualizationTheme = VisualizationTheme):
        self.theme = theme
        self.decision_order = ['ACCEPT', 'REJECT', 'REVISE', 'UNKNOWN']
    
    def calculate_positions(
        self, 
        graph: PlanReactGraph
    ) -> Dict[str, Tuple[float, float]]:
        """Calculate optimal positions for all nodes in the graph."""
        pos = {}
        max_round = graph.get_round_count()
        
        for round_num in range(1, max_round + 1):
            plan_pos = self._position_plan_nodes(graph, round_num)
            pos.update(plan_pos)
        
        return pos
    
    def _position_plan_nodes(
        self, 
        graph: PlanReactGraph, 
        round_num: int
    ) -> Dict[str, Tuple[float, float]]:
        """Position plan nodes for a specific round."""
        pos = {}
        plan_nodes = graph.get_plan_nodes_for_round(round_num)
        
        if not plan_nodes:
            return pos
        
        # X position: same for all nodes in this round
        x_pos = (round_num - 1) * self.theme.ROUND_X_SPACING
        
        # Group nodes by decision type
        decision_groups = defaultdict(list)
        for uid, node in plan_nodes.items():
            decision_groups[node.decision_value].append(uid)
        
        # Sort UIDs within each group
        for decision in decision_groups:
            decision_groups[decision].sort()
        
        # Assign y positions
        y_pos = 0
        for decision in self.decision_order:
            if decision in decision_groups:
                for uid in decision_groups[decision]:
                    pos[uid] = (x_pos, y_pos)
                    y_pos += 1
                
                # Add spacing between groups
                next_decisions = [d for d in self.decision_order 
                                if d in decision_groups and 
                                self.decision_order.index(d) > self.decision_order.index(decision)]
                if next_decisions:
                    y_pos += self.theme.GROUP_SPACING
        
        return pos


def _load_svg_icon(svg_path: Path, size: int = 48) -> np.ndarray:
    """Load an SVG file and return it as an RGBA numpy array."""
    import cairosvg
    with open(svg_path, 'rb') as f:
        svg_bytes = f.read()
    png_data = cairosvg.svg2png(bytestring=svg_bytes, output_width=size, output_height=size)
    img = _PILImage.open(_io.BytesIO(png_data)).convert('RGBA')
    return np.array(img)


def plot_graph_hierarchical(
    plan_react_graph: PlanReactGraph,
    output_path: Path,
    figsize: Optional[Tuple[int, int]] = None,
    theme: VisualizationTheme = VisualizationTheme,
    ops_data: Optional[Dict] = None,
    icons_dir: Optional[Path] = None,
) -> None:
    """Plot the graph with an enhanced hierarchical layout."""
    try:

        logger.info("Creating hierarchical visualization...")

        plt.rcParams['text.usetex'] = False
        plt.rcParams['mathtext.default'] = 'regular'

        # Calculate positions
        positioner = NodePositioner(theme)
        pos = positioner.calculate_positions(plan_react_graph)

        if not pos:
            logger.warning("No nodes to visualize")
            return

        # Auto-compute figsize from graph dimensions if not supplied
        if figsize is None:
            n_rounds    = plan_react_graph.get_round_count()
            max_nodes   = max(
                len(plan_react_graph.get_plan_nodes_for_round(r))
                for r in range(1, n_rounds + 1)
            )
            fig_w = n_rounds * theme.WIDTH_PER_ROUND
            fig_h = max_nodes * theme.HEIGHT_PER_NODE + theme.HEIGHT_PADDING
            figsize = (fig_w, fig_h)
            logger.info(f"Auto figsize: {figsize}  ({n_rounds} rounds, {max_nodes} max nodes/round)")

        # Create matplotlib figure
        fig, ax = plt.subplots(figsize=figsize)
        
        # Draw edges between rounds
        _draw_edges_between_rounds(ax, plan_react_graph, pos, theme)
        
        # Build icon cache from SVGs if provided
        icon_cache: Dict[str, np.ndarray] = {}
        if ops_data and icons_dir:
            needed: set = set()
            for entry in ops_data.values():
                needed.add(entry.get('change_operation', 'UNKNOWN'))
                needed.add(entry.get('component_category', 'UNKNOWN'))
            fallback = icons_dir / 'UNKNOWN.svg'
            for name in needed:
                svg_path = icons_dir / f'{name}.svg'
                if not svg_path.exists():
                    svg_path = fallback
                if svg_path.exists():
                    try:
                        icon_cache[name] = _load_svg_icon(svg_path)
                    except Exception as e:
                        logger.warning(f"Could not load icon {svg_path}: {e}")

        # Draw plan nodes
        _draw_plan_nodes(ax, plan_react_graph, pos, theme, ops_data or {}, icon_cache)
        
        # Add round labels
        _add_round_labels(ax, plan_react_graph, pos)
        
        # Format plot
        _format_plot(ax, pos, plan_react_graph, theme)
        
        # Save main graph
        plt.savefig(output_path, dpi=500, bbox_inches='tight', pad_inches=0.2)
        logger.info(f"Graph saved to: {output_path}")
        plt.close()

        # Save legend as a separate image alongside the graph
        legend_path = output_path.parent / "fig-res-exploration-legend.png"
        _save_legend(legend_path, theme)
        
    except Exception as e:
        logger.error(f"Error creating visualization: {e}")
        raise


def _draw_edges_between_rounds(
    ax: plt.Axes, 
    graph: PlanReactGraph, 
    pos: Dict[str, Tuple[float, float]],
    theme: VisualizationTheme
) -> None:
    """Draw edges between plan nodes across rounds based on react logs."""
    for edge in graph.all_edges:
        from_uid = edge.from_plan_uid
        
        if from_uid not in pos:
            continue
        
        for react_uid in edge.to_react_uids:
            if react_uid in graph.all_plan_nodes:
                to_uid = react_uid
                
                if to_uid in pos:
                    from_x, from_y = pos[from_uid]
                    to_x, to_y = pos[to_uid]
                    
                    source_x = from_x + theme.STRIP_WIDTH / 2
                    target_x = to_x - theme.STRIP_WIDTH / 2
                    
                    ax.annotate(
                        '', 
                        xy=(target_x, to_y),
                        xytext=(source_x, from_y),
                        arrowprops=dict(
                            arrowstyle='->', 
                            color='black', 
                            lw=1.2, 
                            alpha=theme.EDGE_ALPHA,
                            connectionstyle='arc3,rad=0'
                        ),
                        zorder=1
                    )


def _draw_plan_nodes(
    ax: plt.Axes,
    graph: PlanReactGraph,
    pos: Dict[str, Tuple[float, float]],
    theme: VisualizationTheme,
    ops_data: Dict,
    icon_cache: Dict[str, np.ndarray],
) -> None:
    """Draw plan nodes with decision-based coloring and operation/category icons."""
    max_round = graph.get_round_count()
    icon_zoom  = 0.45
    icon_x_gap = 0.15   # spacing between the two icons, centered on the node

    for round_num in range(1, max_round + 1):
        plan_nodes = graph.get_plan_nodes_for_round(round_num)

        for uid, node in plan_nodes.items():
            if uid not in pos:
                continue

            x, y = pos[uid]
            color = theme.get_color(node.decision_value)

            # Draw node rectangle
            rect = Rectangle(
                (x - theme.STRIP_WIDTH/2, y - theme.STRIP_HEIGHT/2),
                theme.STRIP_WIDTH,
                theme.STRIP_HEIGHT,
                facecolor=color,
                edgecolor='none',
                linewidth=0,
                alpha=theme.NODE_ALPHA,
                zorder=2
            )
            ax.add_patch(rect)

            # Draw operation + category icons to the right of the node
            ops_entry = ops_data.get(uid, {})
            op_name  = ops_entry.get('change_operation', 'UNKNOWN')
            cat_name = ops_entry.get('component_category', 'UNKNOWN')

            # Centre the two icons as a pair on the node centre
            offsets = (-icon_x_gap / 2, icon_x_gap / 2)
            for x_off, name in zip(offsets, (op_name, cat_name)):
                arr = icon_cache.get(name)
                if arr is None:
                    continue
                faded = arr.copy()
                faded[..., 3] = (faded[..., 3] * 0.85).astype(arr.dtype)
                im = OffsetImage(faded, zoom=icon_zoom)
                ab = AnnotationBbox(im, (x + x_off, y), frameon=False, zorder=5)
                ax.add_artist(ab)
            
            # Highlight CaseSad nodes
            if node.is_case_almost_acceptance:
                border_rect = Rectangle(
                    (x - theme.STRIP_WIDTH/2 - 0.0, y - theme.STRIP_HEIGHT/2 - 0.0),
                    theme.STRIP_WIDTH + 0.0,
                    theme.STRIP_HEIGHT + 0.0,
                    facecolor='none',
                    edgecolor=theme.get_color('CASE_ALMOST'),
                    linewidth=theme.CASE_ALMOST_BORDER_WIDTH,
                    linestyle='--',
                    alpha=0.9,
                    zorder=3
                )
                ax.add_patch(border_rect)
            
            # # Highlight CaseHappy nodes
            # if node.is_case_happy:
            #     border_rect = Rectangle(
            #         (x - theme.STRIP_WIDTH/2 - 0.0, y - theme.STRIP_HEIGHT/2 - 0.0),
            #         theme.STRIP_WIDTH + 0.0,
            #         theme.STRIP_HEIGHT + 0.0,
            #         facecolor='none',
            #         edgecolor=theme.get_color('CASE_HAPPY'),
            #         linewidth=theme.CASE_HAPPY_BORDER_WIDTH,
            #         linestyle='--',
            #         alpha=0.9,
            #         zorder=3
            #     )
            #     ax.add_patch(border_rect)


def _add_round_labels(
    ax: plt.Axes,
    graph: PlanReactGraph,
    pos: Dict[str, Tuple[float, float]]
) -> None:
    """Add round labels at the bottom, centrally aligned with plan nodes."""
    if not pos:
        return
    
    all_y = [p[1] for p in pos.values()]
    bottom_y = min(all_y) - 2.0

    max_round = graph.get_round_count()
    for round_num in range(1, max_round + 1):
        plan_nodes = graph.get_plan_nodes_for_round(round_num)
        
        if not plan_nodes:
            continue
        
        round_x_positions = []
        for uid in plan_nodes.keys():
            if uid in pos:
                round_x_positions.append(pos[uid][0])
        
        if round_x_positions:
            center_x = round_x_positions[0]
            
            round_data = graph.rounds.get(round_num)
            save_id = round_data.save_id if round_data else None
            label = f'Round {round_num}'
            
            ax.text(
                center_x, bottom_y, label,
                ha='center', va='top',
                fontsize=14, fontweight='bold',
                bbox=dict(
                    boxstyle='round,pad=0.5',
                    facecolor='wheat',
                    alpha=0.20,
                    edgecolor='grey',
                    linewidth=0.5
                ),
                zorder=4
            )


def _save_legend(output_path: Path, theme: VisualizationTheme) -> None:
    """Save the decision legend as a standalone image."""
    decision_labels = {
        'ACCEPT': r'$\mathit{X_{ACCEPT}}$',
        'REVISE': r'$\mathit{X_{REVISE}}$',
        'REJECT': r'$\mathit{X_{REJECT}}$',
    }
    patches = [
        mpatches.Patch(facecolor=theme.get_color(k), edgecolor='none', label=v)
        for k, v in decision_labels.items()
    ]

    fig, ax = plt.subplots(figsize=(2, 1.4))
    ax.axis('off')
    leg = ax.legend(
        handles=patches,
        loc='center',
        ncol=1,
        fontsize=14,
        framealpha=0.9,
        edgecolor='black',
    )
    fig.tight_layout()
    fig.savefig(output_path, dpi=600, bbox_inches='tight')
    plt.close(fig)
    logger.info(f"Legend saved to: {output_path}")


def _format_plot(
    ax: plt.Axes,
    pos: Dict[str, Tuple[float, float]],
    graph: PlanReactGraph,
    theme: VisualizationTheme
) -> None:
    """Format the plot with title and axis settings."""
    ax.axis('off')
    
    if pos:
        all_x = [p[0] for p in pos.values()]
        all_y = [p[1] for p in pos.values()]
        
        x_padding = 0.5
        y_padding_top = 1.0
        y_padding_bottom = 2.5
        
        ax.set_xlim(min(all_x) - x_padding, max(all_x) + x_padding)
        ax.set_ylim(min(all_y) - y_padding_bottom, max(all_y) + y_padding_top)

# ============================================================================
# Main Function
# ============================================================================

def main(plot_project_name=None):
    
    """
    Main function with enhanced execution flow and all visualizations enabled.
    """

    try:
        # Point to engines/test_name directory relative to script location
        log_dir = Path(os.path.join(get_project_root(), 'res', 'engines', plot_project_name))

        # Build graph
        logger.info("Building graph from log files...")
        graph = PlanReactGraph.from_log_files(log_dir, validate=True)
        
        # Export graph data
        logger.info("Exporting graph data...")
        with open(log_dir / 'graph_export.json', 'w', encoding='utf-8') as f:
            json.dump(graph.to_dict(), f, indent=2)
        logger.info(f"Graph data exported to: {log_dir / 'graph_export.json'}")
        
        # Create all visualizations
        logger.info("Creating visualizations...")
        
        # Create figures subfolder
        figures_dir = log_dir / 'figures'
        figures_dir.mkdir(exist_ok=True, parents=True)
        
        plot_graph_hierarchical(graph, figures_dir / 'fig-res-exploration-process-graph.png')

        logger.info("All visualizations completed successfully!")
        
    except Exception as e:
        logger.error(f"Error in main: {e}")
        raise


if __name__ == '__main__':

    config = get_project_config()
    plot_project_name = config.get('PROJECT_NAME', 'Error')
    main(plot_project_name=plot_project_name)