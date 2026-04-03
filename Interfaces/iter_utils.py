"""
Operation Analysis and Similarity Matching System

This module provides a class-based approach to operation assessment analysis
and similarity matching, offering better encapsulation and state management
compared to the functional approach in iter_utils.py.
"""

from typing import Dict, List, Tuple, Any, Optional
import json
import os
import random
from Interfaces.utils import RESET, RED, GREEN, BLUE, ORANGE
from Interfaces.utils import GREY, YELLOW, PURPLE, MAGENTA, CYAN
from Interfaces.utils import _save_revision_log

class OperationMechanism:
    """
    Unified class for operation assessment analysis, decision making, and similarity matching.
    
    This class encapsulates all functionality related to:
    - Analyzing operation assessments and generating decisions
    - Finding similar operations between revision and tosee pools
    - Providing visual feedback and maintaining state across operations
    
    It provides a clean interface for configuration and customization of both
    planning and reaction operations.
    """
    
    # Decision tokens (avoid typos)
    DEC_ACCEPT_RESOLVE = "accept-resolve"
    DEC_REVISE_BETTER = "revise-better"
    DEC_REVISE_WORSE = "revise-worse"
    DEC_EXEMPT = "exempt-unchanged"
    DEC_REJECT_NEWISSUE = "reject-newissue"
    
    def __init__(self, 
        # Planning mechanism parameters
        display_all_labels: bool = True,
        skip_reference_operation: bool = True,
        top_k: int = 3,):
        """
        Initialize the OperationMechanism with configuration options for both planning and reaction.
        
        Args:
            # Planning mechanism parameters
            use_symbols (bool): Whether to use symbols in output formatting
            display_all_labels (bool): Whether to show detailed label information
            skip_reference_operation (bool): Whether to skip operation "0000"
            # React mechanism parameters
            top_k (int): Number of most similar matches to return per revision operation
        """
        # Planning mechanism configuration
        self.display_all_labels = display_all_labels
        self.skip_reference_operation = skip_reference_operation
        
        # React mechanism configuration
        self.top_k = top_k

        # Color and tag mappings for decision buckets
        self._color_by_bucket = {
            "accept": GREEN,
            "exempt": GREY,
            "reject": PURPLE,
            "revise-better": CYAN,
            "revise-worse": CYAN,
            "unknown": RED,
        }
        
        self._tag_by_bucket = {
            "accept": "accept",
            "exempt": "exempt",
            "reject": "reject",
            "revise-better": "revise-better",
            "revise-worse": "revise-worse",
            "unknown": "unknown",
        }
        
        # Similarity level priorities (higher = more important)
        self._level_priorities = {
            'operation_type': 2, 
            'operation_components': 1  # Lowest priority
        }
        
        # Store analysis results
        self.decisions = {}
        self.statistics = {}
        self.global_labels = {}
    
    def _decision_bucket(self, decision: str) -> str:
        """
        Categorize a decision string into one of four main buckets based on its prefix.
        
        Args:
            decision (str): The decision string to categorize
            
        Returns:
            str: The bucket category ("accept", "exempt", "reject", "revise", or "unknown")
        """
        if decision.startswith("accept"):
            return "accept"
        if decision.startswith("exempt"):
            return "exempt"
        if decision.startswith("reject"):
            return "reject"
        if decision.startswith("revise-better"):
            return "revise-better"
        if decision.startswith("revise-worse"):
            return "revise-worse"
        return "unknown"

    # ==========================================================================
    # planning mechanism for single rule (multiple issues identified).
    def _planning_mechanism_for_single_rule(self, clause_level: str, labels: list) -> str:
        """
        Classify the decision for a clause level based on collected issue labels.
        
        Args:
            clause_level (str): Identifier for the clause being classified
            labels (list): List of issue labels collected for this clause
            
        Returns:
            str: Decision constant
            
        Raises:
            ValueError: If no labels provided or unexpected label combination encountered
        """
        # Planning mechanism at the single-rule level.
        
        if not labels:
            raise ValueError("No labels found for clause {}, cannot classify.".format(clause_level))
        
        unique_labels = set(labels)

        if "operation_has_no_reference" in unique_labels:
            # \If{$I_{new} \in I$} 
            return self.DEC_REJECT_NEWISSUE         # reject since it is a new issue that does not exist in the reference model.

        elif unique_labels == {"unchanged"}:
            # \ElsIf{$I = \{I_{unaffected}\}$} 
            return self.DEC_EXEMPT                  # exempt since it is unaffected compared to the reference model.

        elif "worse" in unique_labels and unique_labels.issubset({"worse", "unchanged", "better", "resolve"}):
                # \ElsIf{$I_{deteriorated} \in I$ \textbf{and} $I \subseteq \{I_{resolved}, I_{lessened}, I_{deteriorated}, I_{unaffected}\}$}
                return self.DEC_REVISE_WORSE            # revise since it is deteriorated but not directly rejected.
        else:
            if "resolve" in unique_labels and unique_labels.issubset(
                {"resolve", "better", "unchanged"}): 
                # \If{$I_{resolved} \in I$ \textbf{and} $I \subseteq \{I_{resolved}, I_{lessened}, I_{exempt}\}$}
                return self.DEC_ACCEPT_RESOLVE      # accept since it is resolved or improved and not deteriorated.

            elif "operation_with_invalid_values" in unique_labels:
                print (f"[DEBUG]: Clause {clause_level} has invalid values, treating as worse.")
                return self.DEC_REVISE_WORSE        # [tbd]the current invlaid cases are treated as worse but not direct reject.

            else:
                return self.DEC_REVISE_BETTER       # revise since it is not directly accepted but also not clearly worse.
            
    # ==========================================================================
    # planning mechanism for multiple rules (each with multiple issues identified).
    def _planning_mechanism_for_multiple_rules(
        self, 
        combo_prioritized: dict,
        enable_prioritization=False, 
        clause_prioritization_map=None) -> str:
        """
        Generate a global decision label for an operation based on clause-level decision counts.
        
        Args:
            combo (dict): Dictionary containing counts for each decision bucket
            
        Returns:
            str: Global decision label ("REJECT", "ACCEPT", or "REVISE")
        """

        # Extract clause lists (default to empty lists if missing)
        accept_clauses = combo_prioritized.get("accept", [])
        exempt_clauses = combo_prioritized.get("exempt", [])
        reject_clauses = combo_prioritized.get("reject", [])
        revise_up_clauses = combo_prioritized.get("revise-better", [])
        revise_down_clauses = combo_prioritized.get("revise-worse", [])
        unknown_clauses = combo_prioritized.get("unknown", [])

        # Counts
        combo = {
            "accept": len(accept_clauses),
            "exempt": len(exempt_clauses),
            "reject": len(reject_clauses),
            "revise-better": len(revise_up_clauses),
            "revise-worse": len(revise_down_clauses),
            "unknown": len(unknown_clauses),
        }

        total = (
            combo["accept"]
            + combo["exempt"]
            + combo["reject"]
            + combo["revise-better"]
            + combo["revise-worse"]
            + combo["unknown"]
        )
        
        # Helper to get max priority weight for a set of clauses
        def _max_weight(clause_list):
            if not clause_list or clause_prioritization_map is None:
                return None
            return max([clause_prioritization_map[clause] for clause in clause_list])

        # 1) If all are EXEMPT -> REJECT
        if total > 0 and combo["exempt"] == total:
            multi_decision = "REJECT"
            return multi_decision

        # 2) If any ACCEPT exists
        if combo["accept"] > 0:

            # 2a) Only ACCEPT + EXEMPT + REVISE-UP present -> ACCEPT
            if (
                combo["accept"] > 0
                and combo["reject"] == 0
                and combo["revise-worse"] == 0
                and combo["unknown"] == 0
                and combo["accept"] + combo["exempt"] + combo["revise-better"] == total
            ):
                multi_decision = "ACCEPT"
                return multi_decision

            # 2b) ACCEPT exists and REJECT exists -> compare weights
            if combo["reject"] > 0:
                if enable_prioritization and clause_prioritization_map is not None:
                    accept_prio = _max_weight(accept_clauses)
                    reject_prio = _max_weight(reject_clauses)

                    # If accept has strictly higher priority -> ACCEPT; else -> REJECT
                    if accept_prio is not None and reject_prio is not None and accept_prio > reject_prio:
                        multi_decision = "ACCEPT"
                        print(f'-            -            -            -            -            -            -            | {GREEN}ACCEPT{RESET} chosen over {PURPLE}REJECT{RESET} |')
                        return multi_decision
                    else:
                        multi_decision = "REJECT"
                        print(f'-            -            -            -            -            -            -            | {PURPLE}REJECT{RESET} chosen over {GREEN}ACCEPT{RESET} |')
                        return multi_decision
                else:
                    # No prioritization: conservative tie-breaking -> REJECT
                    multi_decision = "REJECT"
                    return multi_decision

            # 2c) ACCEPT exists, no REJECT, but REVISE-WORSE present -> compare weights
            if combo["revise-worse"] > 0:
                if enable_prioritization and clause_prioritization_map is not None:
                    accept_prio = _max_weight(accept_clauses)
                    revise_down_prio = _max_weight(revise_down_clauses)

                    # If accept has strictly higher priority -> ACCEPT; else -> REVISE
                    if (
                        accept_prio is not None
                        and revise_down_prio is not None
                        and accept_prio > revise_down_prio
                    ):
                        multi_decision = "ACCEPT"
                        print(f'-            -            -            -            -            -            -            | {GREEN}ACCEPT{RESET} chosen over {MAGENTA}REVISE{RESET} |')
                        return multi_decision
                    else:
                        multi_decision = "REVISE"
                        print(f'-            -            -            -            -            -            -            | {MAGENTA}REVISE{RESET} chosen over {GREEN}ACCEPT{RESET} |')
                        return multi_decision
                else:
                    # No prioritization: conservative tie-breaking -> REVISE
                    multi_decision = "REVISE"
                    return multi_decision

            # 2d) ACCEPT exists, but not in any of the above "clean" patterns
            # (e.g., mix with UNKNOWN, etc.) -> default to REVISE
            multi_decision = "REVISE"
            return multi_decision

        # 3) No ACCEPT exists
        if combo["reject"] > 0:
            # No accept; any reject -> REJECT
            multi_decision = "REJECT"
            return multi_decision

        # No accept, no reject -> REVISE
        multi_decision = "REVISE"
        return multi_decision
    
    # ==========================================================================
    # single rule print summary and the exectution module
    def _print_summary_single_rule(self, operation_id: str, clause_nr: str, decision: str, clause_issues: dict) -> None:
        """Print one clause's issues (key → label) and its decision."""
        b = self._decision_bucket(decision)
        color = self._color_by_bucket.get(b, MAGENTA)
        tag = self._tag_by_bucket.get(b, "unknown")

        if tag == "unknown":
            print(f"{RED}[Warning]{RESET} Decision '{decision}' for operation {operation_id}, clause {clause_nr} does not fit known buckets.")

        print(f"{color}[{tag}]{RESET}{clause_nr}..................................{decision}")
        indent = " " * 10
        for issue_key, issue_data in clause_issues.items():
            label = issue_data.get("label") if isinstance(issue_data, dict) else None
            print(f"{indent}{issue_key}      →      {label}")
                
    def _planning_single_ibc_rule(
        self, 
        operation_assessment: dict,
        summary_verbose: bool = False) -> dict:
        """
        Evaluate each clause independently and return per-operation bucket summaries.
        """
        self.decisions = {}
        res_single_rule_planning = {}

        for operation_id, operation_data in operation_assessment.items():

            # Skip reference operation if configured
            if self.skip_reference_operation and operation_id == "0000":
                print("{}[Info]{} Skipping reference operation: {}".format(BLUE, RESET, operation_id))
                continue

            print(f"------------------------- Operation: {operation_id} -------------------------")
            self.decisions[operation_id] = {}

            # Per-operation bucket counts
            combo = {
                "accept": 0,
                "exempt": 0,
                "reject": 0,
                "revise-better": 0,
                "revise-worse": 0,
                "unknown": 0
            }

            combo_prioritized = {
                "accept": [],
                "exempt": [],
                "reject": [],
                "revise-better": [],
                "revise-worse": [],
                "unknown": []
            }

            # Process each clause level
            for clause_nr, clause_issues in operation_data.items():
                labels = []

                # Collect labels for this clause
                for _, issue_data in clause_issues.items():
                    if "label" in issue_data and issue_data["label"] is not None:
                        labels.append(issue_data["label"])

                # Decide
                decision = self._planning_mechanism_for_single_rule(clause_nr, labels)
                self.decisions[operation_id][clause_nr] = decision

                # Count bucket
                b = self._decision_bucket(decision)
                if b not in combo:
                    combo["unknown"] += 1
                    combo_prioritized["unknown"].append(clause_nr)
                else:
                    combo[b] += 1
                    combo_prioritized[b].append(clause_nr)

                # Print decision with color coding
                if summary_verbose:
                    self._print_summary_single_rule(operation_id, clause_nr, decision, clause_issues)

            res_single_rule_planning[operation_id] = combo_prioritized

        return res_single_rule_planning
    
    # ==========================================================================
    # multiple rule print summary and the exectution module
    def _print_summary_multiple_rules(self, operation_id: str, combo_prioritized: dict, clause_prioritization_map=None) -> None:
        """2D decision table: columns=buckets, rows=clauses sorted by weight asc, global decision at end."""

        BUCKETS = [
            ("accept",        GREEN,   "ACCEPT"),
            ("exempt",        GREY,    "EXEMPT"),
            ("reject",        PURPLE,  "REJECT"),
            ("revise-worse",  MAGENTA, "REVISE(worse)"),
            ("revise-better", CYAN,    "REVISE(better)"),
        ]

        # Collect (weight, clause, bucket), sort low→high (None last)
        get_w = (lambda c: clause_prioritization_map.get(c)) if clause_prioritization_map else (lambda _: None)
        all_entries = [
            (get_w(clause), clause, bucket)
            for bucket, _, _ in BUCKETS
            for clause in combo_prioritized.get(bucket, [])
        ]
        all_entries.sort(key=lambda x: (x[0] is None, x[0] or 0))

        col_widths   = [max(len(label), 6) for _, _, label in BUCKETS]
        clause_col_w = max((len(c) + 10 for _, c, _ in all_entries), default=20)
        sep = f"  {'─' * (clause_col_w + sum(w + 4 for w in col_widths) + 2)}"

        # Header
        print(f"======================================{operation_id}======================================")
        print(f"  {'':>{clause_col_w}}  " + "".join(f"  {color}{label:^{w}}{RESET}" for (_, color, label), w in zip(BUCKETS, col_widths)))

        # Count row
        combo = {k: len(v) for k, v in combo_prioritized.items()}
        print(f"  {'count':>{clause_col_w}}  " + "".join(f"  {color}{combo.get(b, 0):^{w}}{RESET}" for (b, color, _), w in zip(BUCKETS, col_widths)))
        print(sep)

        # One row per clause
        for weight, clause, bucket in all_entries:
            row_label = f"{clause} (w={weight})" if weight is not None else f"{clause} (w=n/a)"
            row = f"  {row_label:>{clause_col_w}}  "
            for (b, color, _), w in zip(BUCKETS, col_widths):
                row += f"  {color}{'●':^{w}}{RESET}" if b == bucket else f"  {' ':^{w}}"
            print(row)

        # Global decision
        print(sep)
        if combo_prioritized.get("reject"):           gd_color, gd_label = PURPLE,  "REJECT"
        elif combo_prioritized.get("revise-worse"):   gd_color, gd_label = MAGENTA, "REVISE (worse)"
        elif combo_prioritized.get("revise-better"):  gd_color, gd_label = CYAN,    "REVISE (better)"
        else:                                         gd_color, gd_label = GREEN,   "ACCEPT"
    
    # =============================================================================
    # =============================================================================
    # planning without ablation study.
    def _planning_multiple_ibc_rules(
        self,
        res_single_rule_planning: dict,
        enable_prioritization: bool = False,
        clause_prioritization_map=None,
        summary_verbose: bool = False) -> dict:
        """
        Aggregate per-clause bucket summaries into a global decision per operation.
        """

        for operation_id, combo_prioritized in res_single_rule_planning.items():
         
            res_multiple_rule_planning = self._planning_mechanism_for_multiple_rules(
                combo_prioritized,
                enable_prioritization,
                clause_prioritization_map)
            
            self.decisions[operation_id]['all'] = res_multiple_rule_planning
            console_color_of_global_decision = {"ACCEPT": GREEN, "REJECT": PURPLE, "REVISE": CYAN}.get(res_multiple_rule_planning, RED)
            
            # Print combination summary.
            if summary_verbose:
                self._print_summary_multiple_rules(operation_id, combo_prioritized, clause_prioritization_map)
            print(f"{console_color_of_global_decision} [Global Decision]: {res_multiple_rule_planning} {RESET}\n")

        return self.decisions

    # --------------------------------------------------------------------------
    # planning with ablation study.
    def _fallback_planning_multiple_ibc_rules(
        self,
        res_single_rule_planning: dict,
        enable_prioritization: bool = False,
        clause_prioritization_map=None,
        summary_verbose: bool = True) -> dict:
        """
        Naive fallback for ablation study: ignore multi-rule conflict resolution.
        If any clause is accepted, the operation is ACCEPT.
        Otherwise, if any clause is rejected, the operation is REJECT.
        Otherwise, REVISE.
        """

        for operation_id, combo_prioritized in res_single_rule_planning.items():

            accept_clauses  = combo_prioritized.get("accept",  [])
            reject_clauses  = combo_prioritized.get("reject",  [])
            exempt_clauses  = combo_prioritized.get("exempt",  [])

            total = sum(len(v) for v in combo_prioritized.values())

            # All exempt → REJECT (mirrors main path)
            if total > 0 and len(exempt_clauses) == total:
                naive_decision = "REJECT"

            # Any accept → ACCEPT (no conflict resolution)
            elif len(accept_clauses) > 0:
                naive_decision = "ACCEPT"

            # No accept, any reject → REJECT
            elif len(reject_clauses) > 0:
                naive_decision = "REJECT"

            # Otherwise → REVISE
            else:
                naive_decision = "REVISE"

            self.decisions[operation_id]['all'] = naive_decision
            console_color_of_global_decision = {"ACCEPT": GREEN, "REJECT": PURPLE, "REVISE": CYAN}.get(naive_decision, RED)

            if summary_verbose:
                self._print_summary_multiple_rules(operation_id, combo_prioritized, clause_prioritization_map)
            print(f"{console_color_of_global_decision} [Global Decision (naive)]: {naive_decision} {RESET}\n")

        return self.decisions

    # =============================================================================
    # =============================================================================

    def compute_decision_statistics(self) -> dict:
        """
        Compute statistical summary of decisions across all operations.
        
        Returns:
            dict: Summary counts for each decision type
        """
        if not self.decisions:
            return {}
            
        summary = {
            self.DEC_ACCEPT_RESOLVE: 0,
            self.DEC_EXEMPT: 0,
            self.DEC_REVISE_WORSE: 0,
            self.DEC_REVISE_BETTER: 0,
            self.DEC_REJECT_NEWISSUE: 0
        }

        for _, operation_decisions in self.decisions.items():
            for _, decision in operation_decisions.items():
                if decision == self.DEC_REJECT_NEWISSUE:
                    summary[self.DEC_REJECT_NEWISSUE] += 1
                elif decision == self.DEC_EXEMPT:
                    summary[self.DEC_EXEMPT] += 1
                elif decision == self.DEC_ACCEPT_RESOLVE:
                    summary[self.DEC_ACCEPT_RESOLVE] += 1
                elif decision == self.DEC_REVISE_WORSE:
                    summary[self.DEC_REVISE_WORSE] += 1
                elif decision == self.DEC_REVISE_BETTER:
                    summary[self.DEC_REVISE_BETTER] += 1
                else:
                    raise ValueError("Unknown decision encountered: {}".format(decision))
        
        self.statistics = summary
        return summary
    
    def _build_operation_combo(self, decisions_for_one_op: dict) -> dict:
        """Count decision buckets for a single operation."""
        combo = {"accept": 0, "exempt": 0, "reject": 0, "revise-better": 0, "revise-worse": 0, "unknown": 0}
        for _, decision in decisions_for_one_op.items():
            b = self._decision_bucket(decision)
            if b in combo:
                combo[b] += 1
            else:
                combo["unknown"] += 1
        return combo
    
    # - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
    # ==========================================================================
    # Similarity-based reaction mechanism
    # ==========================================================================
    def _parse_operation_value(
        self, value: List) -> Dict[str, Any]:
        """
        Parse operation value list into structured components for similarity analysis.
        Args:
            value (List): Operation value in expected format
        Returns:
            Dict[str, Any]: Structured operation components
        """
        if len(value) < 2:
            raise ValueError(f"Invalid operation value format: {value}")
            
        return {
            'issue_source': value[0], # used for matching.
            'operation_type': value[1][0] if isinstance(value[1], tuple) and len(value[1]) > 0 else None, # used for similarity calculation.
            'operation_components': value[1][1:] if isinstance(value[1], tuple) and len(value[1]) > 1 else [] # used for similarity calculation.
        }
    
    def _calculate_component_similarity(self, comp1: List, comp2: List) -> float:
        """
        Calculate similarity between operation components using Jaccard index.
        
        Args:
            comp1 (List): First list of operation components
            comp2 (List): Second list of operation components
            
        Returns:
            float: Similarity score between 0.0 and 1.0
        """
        if not comp1 and not comp2:
            return 1.0
        if not comp1 or not comp2:
            return 0.0
            
        set1, set2 = set(comp1), set(comp2)
        intersection = len(set1.intersection(set2))
        union = len(set1.union(set2))
        
        return intersection / union if union > 0 else 0.0
    
    def _calculate_operation_type_similarity(self, type1: str, type2: str) -> float:
        """
        Calculate similarity between operation types with partial matching support.
        
        Args:
            type1 (str): First operation type to compare
            type2 (str): Second operation type to compare
             
        Returns:
            float: Similarity score
        """
        if type1 == type2:
            # DOOR,CREATE vs. DOOR,CREATE -> 1.0
            return 1.0
        
        base1 = type1.split(',')[0] if ',' in type1 else type1
        base2 = type2.split(',')[0] if ',' in type2 else type2
        
        if base1 == base2:
            # DOOR,CREATE vs. DOOR,DELETE -> 0.5
            return 0.5
        
        # DOOR,CREATE vs. WINDOW,CREATE -> 0.0
        return 0.0
    
    def _calculate_similarity_score(
        self, 
        revision_value: List, 
        tosee_value: List) -> Tuple[float, Dict[str, Any]]:
        """
        Calculate comprehensive similarity score between two operations.
        
        Args:
            revision_value: Operation from revision pool
            tosee_value: Operation from tosee pool  
            enabled_levels: List of levels to compare
            
        Returns:
            Tuple of (total_score, detailed_breakdown)
        """
        enabled_levels = list(self._level_priorities.keys())
            
        rev_parsed,tosee_parsed = self._parse_operation_value(revision_value), self._parse_operation_value(tosee_value)
        level_scores, level_matches = {},{}
        
        if 'operation_type' in enabled_levels:
            score = self._calculate_operation_type_similarity(
                rev_parsed['operation_type'] or '', 
                tosee_parsed['operation_type'] or ''
            )
            level_scores['operation_type'] = score
            level_matches['operation_type'] = score == 1.0

            # DOOR,CREATE vs. DOOR,CREATE -> 1.0
            # DOOR,CREATE vs. DOOR,DELETE -> 0.5
            # DOOR,CREATE vs. WINDOW,CREATE -> 0.0

        if 'operation_components' in enabled_levels:

            score = self._calculate_component_similarity(
                rev_parsed['operation_components'], 
                tosee_parsed['operation_components']
            )
            level_scores['operation_components'] = score
            level_matches['operation_components'] = score == 1.0

        # Calculate weighted total score
        total_score = 0.0
        max_possible_score = 0.0
        
        for level in enabled_levels:
            if level in level_scores:
                priority = self._level_priorities[level]
                total_score += level_scores[level] * priority
                max_possible_score += priority
        
        normalized_score = total_score / max_possible_score if max_possible_score > 0 else 0.0
        
        breakdown = {
            'normalized_score': normalized_score,
            'raw_score': total_score,
            'max_possible_score': max_possible_score,
            'level_scores': level_scores,
            'level_matches': level_matches,
            'is_perfect_match': all(level_matches.get(level, False) for level in enabled_levels)
        }
        
        return normalized_score, breakdown

    def _batch_find_similarities(
        self,
        revision_dict: Dict[str, List],
        tosee_dict: Dict[str, List],
        count_of_missing_solution: int) -> Dict[str, List[Tuple[str, float, Dict[str, Any]]]]:
        """
        Find most similar operations for all revision operations.

        Args:
            revision_dict: Dictionary of revision operations
            tosee_dict: Dictionary of tosee operations
            count_of_missing_solution: Multiplier for top_k results per revision key
            enabled_levels: Which similarity levels to enable

        Returns:
            Dictionary mapping revision_key -> list of similar tosee operations
        """
        results = {}
        count_batch_per_similarity_analysis = self.top_k * count_of_missing_solution

        for rev_key, rev_value in revision_dict.items():
            similarities = []
            for tosee_key, tosee_value in tosee_dict.items():
                try:
                    score, breakdown = self._calculate_similarity_score(rev_value, tosee_value)
                    similarities.append((tosee_key, score, breakdown))
                except Exception as e:
                    print("{}[Error]{} Comparing {} with {}: {}".format(RED, RESET, rev_key, tosee_key, e))
                    continue
            similarities.sort(key=lambda x: (x[2]['is_perfect_match'], x[1]), reverse=True)
            count_batch_per_similarity_analysis = min(count_batch_per_similarity_analysis, len(similarities))
            results[rev_key] = similarities[:count_batch_per_similarity_analysis]

        return results
    
    def _print_similarity_results(
        self,
        all_results: Dict[str, Dict[str, List]]):
        """
        Print similarity results grouped by clause_issue, then by revision operation.

        Args:
            all_results: Dict[clause_issue -> Dict[rev_key -> List[(tosee_key, score, breakdown)]]]
        """
        for clause_issue, results in all_results.items():
            print("\n{}[Clause Issue]{} ===========||  {}  ||===========".format(BLUE, RESET, clause_issue))

            for rev_key, similar_ops in results.items():
                print("  {}[Operation] ------------|| {} {}".format(BLUE, RESET, rev_key))

                try:
                    if not similar_ops:
                        print("    {}[Info]{} No similar operations found.".format(YELLOW, RESET))
                        continue

                    for tosee_key, score, breakdown in similar_ops:
                        print("    [Match] {} (score: {:.3f})".format(tosee_key, score))
                        print("       " + "  ".join("{}: {:.3f}".format(level, level_score).ljust(20) for level, level_score in breakdown['level_scores'].items()))

                except Exception as e:
                    print("    {}[Error]{} Failed to print results: {}".format(RED, RESET, e))
    
    def react_operations_via_similarity(
        self,
        revision_round,
        all_react_data,
        output_directory: str,
        summary_verbose=True) -> Dict:

        """
        Find similar operations between revision and tosee pools.
        
        Args:
            locs_in_pool_uids_revision: Dictionary of revision operations
            locs_in_pool_uids_tosee: Dictionary of tosee operations  
            enabled_levels: Which levels to compare
            
        Returns:
            Dictionary mapping revision_key -> list of similar tosee operations
        """

        all_operation_results, all_relationship_results = {},{}
        for clause_issue, data in all_react_data.items():

            # ----------------------------------------------
            # find similar operations for this clause_issue.
            locs_in_pool_uids_revision = data['both']
            locs_in_pool_uids_tosee = data['pool']
            count_of_missing_solution = data['count']

            results = self._batch_find_similarities(
                locs_in_pool_uids_revision,
                locs_in_pool_uids_tosee,
                count_of_missing_solution=count_of_missing_solution,
            )
            all_operation_results[clause_issue] = results

            # ----------------------------------------------
            # save the adjustement relationships.
            relationships = {}
            for rev_key, similar_ops in results.items():
                # Extract just the tosee_key from each tuple (tosee_key, score, breakdown)
                relationships[rev_key] = [tosee_key for tosee_key, _, _ in similar_ops]
            all_relationship_results[clause_issue] = relationships

        if summary_verbose:
            self._print_similarity_results(all_operation_results)

        return all_operation_results

    # --------------------------------------------------------------------------
    # react with ablation study.
    def _fallback_react_operations_via_similarity(
        self,
        revision_round,
        all_react_data,
        output_directory: str,
        summary_verbose=True) -> Dict:
        """
        Naive fallback: randomly select pool operations as candidates for each
        revision operation, without any similarity scoring.
        Ablates the value of similarity-based matching.
        """
        all_operation_results = {}

        for clause_issue, data in all_react_data.items():
            locs_in_pool_uids_revision = data['both']
            locs_in_pool_uids_tosee    = data['pool']
            count_of_missing_solution  = data['count']

            budget = min(self.top_k * count_of_missing_solution, len(locs_in_pool_uids_tosee))
            pool_keys = list(locs_in_pool_uids_tosee.keys())

            random.seed(int(os.getenv("RANDOM_SEED", "2024")))
            results = {}
            for rev_key in locs_in_pool_uids_revision:
                sampled = random.sample(pool_keys, budget)
                results[rev_key] = [(tosee_key, 0.0, {}) for tosee_key in sampled]

            all_operation_results[clause_issue] = results

        return all_operation_results

# Convenience functions for backward compatibility
def planning_operation(
    revision_handler,
    enable_prioritization=False,
    clause_prioritization_map=None,
    ablate_planning=False,
    **kwargs) -> dict:
    """
    Creates an OperationMechanism instance and runs planning analysis.
    """

    mechanism = OperationMechanism(**kwargs)

    # ---------------------------------------------------------------------------
    # step 1: single rule planning [cannot do ablation study.]
    res_single_rule_planning = mechanism._planning_single_ibc_rule(
        operation_assessment=revision_handler.track_by_operation)

    # step2: multiple rule planning.
    if ablate_planning:
        # plannning ablation: YES 
        res_multiple_rule_planning = mechanism._fallback_planning_multiple_ibc_rules(
            res_single_rule_planning=res_single_rule_planning,
            enable_prioritization=enable_prioritization,
            clause_prioritization_map=clause_prioritization_map)
    else:
        # normal planning.
        res_multiple_rule_planning = mechanism._planning_multiple_ibc_rules(
            res_single_rule_planning=res_single_rule_planning,
            enable_prioritization=enable_prioritization,
            clause_prioritization_map=clause_prioritization_map)
        
        # RECHECK.
        # If all explored operations for a given issue have been rejected,
        # operations are randomly selected from its formalized operation types.
    # ---------------------------------------------------------------------------

    overall_planning_results = {"ACCEPT": [], "REVISE": [], "REJECT": []}
    for operation_id, op_data in res_multiple_rule_planning.items():
        decision = op_data.get("all")
        if decision in overall_planning_results:
            overall_planning_results[decision].append(operation_id)
    
    accepted_ops = set(overall_planning_results["ACCEPT"])
    solutions_per_clause_issue = {
        issue_key: [op for op in ops if op in accepted_ops]
        for issue_key, ops in revision_handler.solutions_for_initial_issues.items()
        if any(op in accepted_ops for op in ops)
    }

    planning_results_per_round = {
        "single_planning_result": res_single_rule_planning,
        "multiple_planning_result": res_multiple_rule_planning,
        "overall_planning_result": overall_planning_results,
        "solutions_per_clause_issue":solutions_per_clause_issue,
    }

    return planning_results_per_round

def react_operation(
    revision_round,
    all_react_data,
    output_directory: str,
    ablate_react=False,
    **kwargs) -> Dict:
    """
    Convenience function for backward compatibility.
    Creates an OperationMechanism instance and runs similarity analysis.
    """
    mechanism = OperationMechanism(**kwargs)

    if ablate_react:
        react_results_per_round = mechanism._fallback_react_operations_via_similarity(
            revision_round,
            all_react_data,
            output_directory)
    else:
        react_results_per_round = mechanism.react_operations_via_similarity(
            revision_round,
            all_react_data,
            output_directory)

    return react_results_per_round