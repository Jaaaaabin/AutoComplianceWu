import os
from typing import List, Optional, Tuple, Any

from Interfaces.utils import RED, YELLOW, RESET, print_abandon, print_completion
from Interfaces.utils import (
    get_project_root, get_ifc_files, get_operations_count_keys, 
    set_openai_model, verify_acc_results_exist
)
from Interfaces.utils import (stop_console_monitor, set_console_no_edit, 
    log_execution, time_task, global_timer
)

from Interfaces.RevisionGlobalManager import EngineGlobalManager

# Import configuration loader
from config import get_project_config, get_clause_prioritization_map, print_project_config

INI_MODEL_ID = "0000"
INI_MODEL_FILENAME = f"{INI_MODEL_ID}.ifc"

# ============================================================================
# DESIGN PIPELINE ORCHESTRATOR
# ============================================================================

class DesignPipeline:
    """Orchestrates the design revision pipeline."""
    
    def __init__(self, config: dict, manager: EngineGlobalManager):
        self.config = config
        self.mgr = manager
        self.engine: Optional[EngineGlobalManager] = None
        self.graph_builder = None
    
    def run_onboarding(self) -> EngineGlobalManager:
        """Execute the initial design onboarding phase."""
        print("[onboarding] Starting design onboard...")
        
        # [design onboarding steps]
        if self.config.get('IF_RUN_BUILD_RESOLUTION', False):
            self._prepare_acc_resolution()
        
        if self.config.get('IF_RUN_INI_REVIT_SOLIBRI_SET', False):
            self._initialize_design_acc()
        
        if self.config.get('IF_RUN_INI_EXTRACT', False):       
            self._extract_initial_acc_results()
    
        # Create dependency graph and plan the alterations
        self._build_dependency_graph()
        self.engine = self._initialize_inference_mechanism()
        
        # Two-stage archive
        self.mgr.save(self.engine, "design_onboard")
        self.mgr._save_engine_operations(self.engine)
        
        return self.engine
    
    def run_design_revision(self) -> tuple:
        """Execute design revision: authoring, checking,  extraction."""

        # [change executions]
        uids_models = None
        try:
            print("[revision] Starting batch authoring...")
            uids_models = self._execute_authoring_batch()
        except Exception as e:
            print(f"[revision] Batch authoring failed: {e}")
            return self.engine, []  # Return current engine state on failure

        if not uids_models:
            return self.engine, []

        # [code compliance checks]
        try:
            print(f"[revision] Starting batch checking...{RED} {len(uids_models)} models {RESET} in total.")
            self._execute_compliance_checks(
                uids_models=uids_models,
                skip_initial_model=True)  # FIXED: Pass skip flag
        except Exception as e:
            print(f"[revision] Batch checking failed: {e}")

        # [results extraction]
        try:
            print(f"[revision] Starting batch extracting...{RED} {len(uids_models)} models {RESET} in total.")
            self._extract_check_results(uids_models)
        except Exception as e:
            print(f"[revision] Batch extracting failed: {e}")

        return self.engine, uids_models
    
    def run_revision_analysis(self, revision_round: int) -> EngineGlobalManager:
        """Analyze revision results and update engine state."""
        
        # [Uids extraction]
        # Extract uids_models FROM engine (not passed as parameter!)
        uids_models = None
        if self.engine is not None:
            uids_models = self.engine.all_mgr.get('revision_in_progress')
        
        revision_hander, decision_results = None, None
        status = "exhausted" # default value.

        # [Results analysis]
        try:
            print("[revision analysis] Starting revision analysis...")
            clause_prioritization_map = get_clause_prioritization_map()
            
            # [**ablation** for plannning_mechanism]
            revision_hander, decision_results = self._call_revision_handler(
                revision_round, uids_models, clause_prioritization_map)
        except Exception as e:
            print(f"[revision analysis] Revision analysis failed: {e}")

        # [Engine update]
        if revision_hander and decision_results:
            try:
                print("[revision analysis] Starting engine state update...")

                # [**ablation** for react_mechanism]
                status = self.engine.auto_update_mgr_revision_analysis(
                    revision_round=revision_round,
                    decision_results=decision_results,
                    tracking_test_name=self.config.get('PROJECT_NAME', 'auto'),
                    react_batch_size=self.config.get('COUNT_SIZE_REACT', 2),
                    min_accept_issue=self.config.get('COUNT_ACCEPT_MIN', 3),
                    ablate_react=self.config.get('ABLATE_REACT', False))
            except Exception as e:
                print(f"[revision analysis] Engine state update failed: {e}")
        
        return self.engine, status
    
    # ========================================================================
    # Private Modularized Helper Methods (Embedded in the main pipeline)
    # ========================================================================
    def _prepare_acc_resolution(self):
        """Prepare building component-level operations and tranform strategies into formalized operation categories."""
        from Interfaces.pipeline.build_authoring_aware_operation import main as build_ops
        from Interfaces.pipeline.transform_resolution import main as transform
        
        build_ops()  # Must run before transform_resolution
        transform()  # Prompts take operators.env as input
    
    def _initialize_design_acc(self):
        """Initialize the process by accessing and storing the original design."""
        from Interfaces.pipeline.authoring_call import main as run_authoring
        from Interfaces.pipeline.pre_check import main as pre_check
        from Interfaces.pipeline.run_check import main as run_check
        from Interfaces.pipeline.post_check import main as post_check
        
        # Authoring initial round
        run_authoring(mode="ini")
        
        # Execute checks on initial model
        pre_check(model_filename=INI_MODEL_FILENAME)
        run_check()
        post_check(model_filename=INI_MODEL_FILENAME)
        
    def _extract_initial_acc_results(self):
        """Initialize the process by accessing and storing the original design."""
        from Interfaces.pipeline.extract_check import main as extract_check

        # Extract results
        extract_check(
            model_filename=INI_MODEL_FILENAME,
            ruleset_group_label=self.config.get('RULESET_GROUP_LABEL','7'), # default to the largest set.
            use_existing_llm_res=False) # for the initial check, we force the extraction to run to get the initial checking results.
    
    def _build_dependency_graph(self):
        """Establish the graph representing the building topology."""
        from Interfaces.pipeline.translate_graph import main as translate_graph
        
        self.graph_builder = translate_graph(
            set_display=True,
            convert_html_to_pdf=False,
            ruleset_group_label=self.config.get('RULESET_GROUP_LABEL','7')) # default to the largest set.
    
    def _initialize_inference_mechanism(self) -> EngineGlobalManager:
        """Inference the scopes for application via the graphs."""
        from Interfaces.pipeline.unite_inference_mechanism import main as unite_inference
        
        engine = unite_inference(
            
            self.graph_builder,
            sampling_mode=self.config.get('SAMPLING_MODE',1),
            batch_size=self.config.get('COUNT_SIZE_BATCH', 2))
        return engine
     
    def _execute_authoring_batch(self) -> Optional[List[str]]:
        """Execute the operations in authoring tool in batch mode and return the list of model UIDs that were processed."""
        from Interfaces.pipeline.authoring_call import main as run_authoring
        
        project_root = get_project_root()
        operations_file = os.path.join(
            project_root, "data_from_checks", "operations", "operations_final.json")
        num_models, uids_models = get_operations_count_keys(operations_file)
        
        run_authoring(
            mode="batch",
            use_existing_rvt_res=self.config.get('USE_EXISTING_RVT_RES', True),
            uids_models=uids_models)
        
        return uids_models
    
    def _execute_compliance_checks(
        self, 
        uids_models: Optional[List[str]],
        skip_initial_model: bool = True):  # FIXED: Added parameter
        """Execute the code compliance checks for all models in uids_models. If skip_initial_model is True, it will skip the checks for '0000.ifc'."""
        from Interfaces.pipeline.pre_check import main as pre_check
        from Interfaces.pipeline.run_check import main as run_check
        from Interfaces.pipeline.post_check import main as post_check
        
        models_dir = os.path.join(get_project_root(), "data_from_checks", "models")
        ifc_files = get_ifc_files(models_dir=models_dir, target_filenames=uids_models)

        if not ifc_files:
            print(f"[acc] No IFC files found for the given uids_models: {uids_models}")
            return

        # Process each model individually
        for model_file in ifc_files:
            # FIXED: Use parameter instead of hardcoding
            if skip_initial_model and model_file == INI_MODEL_FILENAME:
                print(f"[acc] Skipping initial model: {model_file}")
                continue

            # Check if results already exist
            if self.config.get('USE_EXISTING_ACC_RES', True):
                all_results_exist, _ = verify_acc_results_exist(model_file)
                if all_results_exist:
                    continue

            print(f"\n[acc] ============ Processing model: {model_file} ============")
            pre_check(model_filename=model_file)
            run_check()
            post_check(model_filename=model_file)
    
    def _extract_check_results(self, uids_models: Optional[List[str]]):
        """Extract the code compliance checking results from BCF files for all models in uids_models."""
        from Interfaces.pipeline.extract_check import main as extract_check
        
        extract_check(
            model_filename=None,
            uids_models=uids_models,
            ruleset_group_label=self.config.get('RULESET_GROUP_LABEL','7'), # default to the largest set.
            use_existing_llm_res=self.config.get('USE_EXISTING_LLM_RES', True))
    
    def _call_revision_handler(
        self, 
        revision_round: int, 
        uids_models: Optional[List[str]],
        clause_prioritization_map: dict) -> Tuple[Any, Any]:
        """Call the revision handler to carry on the execution and feedbacks."""
        from Interfaces.pipeline.revision_handler import main as revision_handler
        
        # --------------------------------------------------
        # ONGOING
        # --------------------------------------------------
        revision_hander, decision_results = revision_handler(
            revision_round=revision_round,
            enable_prioritization=self.config.get('ENABLE_CLAUSE_PRIORITIZATION', True),
            clause_prioritization_map=clause_prioritization_map,
            uids_models=uids_models,
            model_folders=None,
            reference_model=INI_MODEL_ID,
            tracking_test_name=self.config.get('PROJECT_NAME', 'auto'),
            ablate_planning=self.config.get('ABLATE_PLANNING', False))
        return revision_hander, decision_results

# ============================================================================
# MAIN FUNCTION
# ============================================================================

def main(test_name=None):
    """Main entry point matching original main() logic exactly."""
    
    # Load configuration
    config = get_project_config()
    if test_name:
        config['PROJECT_NAME'] = test_name

    # Print configuration
    print_project_config(config)
    EARLY_END_SIGNALS = {"done", "exhausted"}

    try:
        # Initialize
        set_openai_model(config.get('OPENAI_MODEL', 'gpt-4o-mini'))
        mgr = EngineGlobalManager(project_name=config['PROJECT_NAME'])
        
        # Create pipeline
        pipeline = DesignPipeline(config, mgr)
        
        # Run design onboard (with timing)
        print("\n" + "="*80)
        print("[main] PHASE 1: DESIGN ONBOARDING")
        print("="*80)
        with time_task("Design Onboard"):
            engine = pipeline.run_onboarding()
        
        # TEMPORARY: Remove this line to enable revision rounds
        # raise SystemExit()
        
        # Run revision rounds
        pipeline.engine = engine  # Ensure pipeline has the latest engine state before starting rounds    
        print("\n" + "="*80)
        print("[main] PHASE 2: DESIGN REVISION ROUNDS")
        print("="*80)
        num_rounds = config.get('COUNT_REVISION_ROUNDS', 5)
        status = "exhausted"  # default if loop exits without a completed analysis
        for round_num in range(1, num_rounds + 1):
            
            try:
                with time_task(f"Design Revision Round {round_num}"):
                    engine, uids_models = pipeline.run_design_revision()
                    pipeline.engine = engine

                if not uids_models:
                    print(f"{YELLOW}[main] No operations for round {round_num}. Stopping early.{RESET}")
                    break

                with time_task(f"Revision Analysis Round {round_num}"):
                    engine, status = pipeline.run_revision_analysis(round_num)
                    pipeline.engine = engine

            except Exception as e:
                print(f"{RED}[main] Error in revision round {round_num}: {str(e)}{RESET}")
                raise  # or `break` if you want to stop on first failure, not `continue`

            # Save + check status only reached if no exception
            save_name = f"design_revision_analysis_{round_num}"
            mgr.save(engine, save_name)
            print(f"\n[main] Round {round_num} completed and saved as '{save_name}'")

            if status in EARLY_END_SIGNALS:
                print(f"{YELLOW}[main] Early termination after round {round_num}: '{status}'{RESET}")
                if status == "exhausted":
                    print_abandon()
                elif status == "done":
                    print_completion()
                break
        
        print("\n" + "="*80)
        print("[main] PROJECT COMPLETED SUCCESSFULLY!")
        print("="*80)
        return engine
        
    except Exception as e:
        print(f"{RED}[main] Fatal error: {str(e)}{RESET}")
        raise
    finally:
        # Print global timing statistics
        global_timer.print_summary()

# ============================================================================
# ENTRY POINT
# ============================================================================
if __name__ == "__main__":

    test_name = None  # Override if needed

    set_console_no_edit()    
    try:
        config = get_project_config()
        project_name = test_name if test_name else config['PROJECT_NAME']
        
        with log_execution(
            test_name=project_name,
            log_base="engines",
            ) as log_file:
            print(f"[entry] Logging to: {log_file}")
            main(test_name=test_name)
    finally:
        stop_console_monitor()
