import threading
import time
import os
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple

from Interfaces.RevisionHandler import RevisionHandler

from Interfaces.utils import RED, BLUE, RESET, ORANGE, GREEN
from Interfaces.utils import print_step, _save_revision_log, get_project_root
from Interfaces.iter_utils import planning_operation

def revision_analysis(
    revision_round: int,
    uids_models: Optional[List[str]] = None,
    model_folders: Optional[List[str]] = None,
    reference_model: Optional[str] = None,
    tracking_test_name: Optional[str] = None,
) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, Any]], Optional[str]]:
    """
    Run the ensemble analysis pipeline for examining issues across multiple models (Part 1).
    It has an issue-tracking summary by (core_component_GUID, regulation_clause_short) [draft version.] 
    Uses a specified reference model to initialize issue tracking.
    
    Parameters:
        model_folders (List[str], optional): List of model folders to analyze.
                                           If None, analyzes all available models.
        reference_model (str, optional): Model to use as reference for issue tracking.
                                       If None, uses '0000' if available, otherwise first model.
    
    Returns:
        Tuple[pd.DataFrame, Dict[str, Any], str]: DataFrame with issues, analysis results, and tracking path
    """

    print(f"{BLUE}[Analysis]{RESET} Starting ensemble analysis pipeline...")

    try:
        # Initialize the handler
        revision_handler = RevisionHandler(
            revision_round=revision_round,
            tracking_test_name=tracking_test_name)
        
        # Create the analysis pool and set issue tracking reference model
        print(f"{BLUE}[Info]{RESET} Creating analysis pool...")
        
        revision_handler.create_analysis_pool(
            model_folders=model_folders, uids_models=uids_models, reference_model=reference_model)

        if revision_handler.info_issue_tracker is None:
            print(f"{RED}[Aborted]{RESET} Analysis pool creation failed. Stopping.")
            return None

        # Issue-tracking
        print(f"{BLUE}[Info]{RESET} Analyzing issue tracking...")
        revision_handler.analyze_issue_tracking(
            print_summary_by_variant=False,
            print_summary_by_issue=False)
        
        print(f"{BLUE}[Info]{RESET} Planning revisions...")
        revision_handler.revision_planning()
        
        print(f"{BLUE}[Success]{RESET} Analysis completed successfully")
        
        return revision_handler
    
    except Exception as e:
        print(f"{RED}[Error]{RESET} Ensemble analysis failed: {e}")
        return None

def main(
    revision_round: int,
    enable_prioritization: bool,
    clause_prioritization_map: Optional[Dict[str, int]] = None,
    uids_models: Optional[List[str]] = None,
    model_folders: Optional[List[str]] = None,
    reference_model: Optional[str] = None,
    tracking_test_name: Optional[str] = None,
    ablate_planning: bool = False,
) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, Any]]]:
    """
    Run the complete ensemble analysis pipeline with optional visualization.
    
    Parameters:
        model_folders (List[str], optional): List of model folders to analyze.
                                           If None, analyzes all available models.
        reference_model (str, optional): Model to use as reference for issue tracking.
                                       If None, uses '0000' if available, otherwise first model.
        wait_for_viz (bool): Whether to wait for visualization to close before continuing
        run_visualization (bool): Whether to run the visualization part (default: True)
    
    Returns:
        Tuple[pd.DataFrame, Dict[str, Any]]: DataFrame with issues and analysis results
    """
    
    print_step()
    
    # Part 1: Analysis
    revision_handler = revision_analysis(
        revision_round=revision_round,
        model_folders=model_folders,
        uids_models=uids_models,
        reference_model=reference_model,
        tracking_test_name=tracking_test_name,
    )

    if revision_handler is None:
        return None, None

    # Part 2.1:
    decision_results = planning_operation(
        revision_handler=revision_handler,
        enable_prioritization=enable_prioritization,
        clause_prioritization_map=clause_prioritization_map,
        ablate_planning=ablate_planning) #ABLATION

    output_directory = os.path.join(get_project_root(), 'res', 'engines', tracking_test_name)
    
    _save_revision_log(
        revision_round=revision_round,
        relationships=decision_results, 
        output_directory=output_directory,
        log_type='plan',
    )
    return revision_handler, decision_results