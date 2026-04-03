import os
from typing import List, Optional

from Interfaces.utils import RED, YELLOW, RESET
from Interfaces.utils import (
    get_project_root, get_ifc_files, get_operations_count_keys,
    set_openai_model, verify_acc_results_exist
)
from Interfaces.utils import (stop_console_monitor, set_console_no_edit,
    log_execution, time_task, global_timer
)

# Import configuration loader
from config import get_project_config, print_project_config

# ============================================================================
# COMBO DESIGN PIPELINE
# ============================================================================

class ComboPipeline:
    """Orchestrates a single design revision round in combo mode (no onboarding, no multi-round)."""

    def __init__(self, config: dict):
        self.config = config

    def run_design_revision(self) -> List[str]:
        """Execute one round of design revision: authoring, checking, extraction."""

        # [change executions]
        uids_models = None
        try:
            print("[revision] Starting batch authoring...")
            uids_models = self._execute_authoring_batch()
        except Exception as e:
            print(f"[revision] Batch authoring failed: {e}")
            return []

        if not uids_models:
            return []

        # [compliance checks]
        try:
            print(f"[revision] Starting batch checking...{RED} {len(uids_models)} models {RESET} in total.")
            self._execute_compliance_checks(uids_models=uids_models)
        except Exception as e:
            print(f"[revision] Batch checking failed: {e}")

        # [results extraction]
        try:
            print(f"[revision] Starting batch extracting...{RED} {len(uids_models)} models {RESET} in total.")
            self._extract_check_results(uids_models)
        except Exception as e:
            print(f"[revision] Batch extracting failed: {e}")

        return uids_models

    # ========================================================================
    # Private Helper Methods (Combo-specific)
    # ========================================================================

    def _execute_authoring_batch(self) -> Optional[List[str]]:
        """Execute authoring in combo mode and return the list of model UIDs processed."""
        from Interfaces.pipeline.authoring_call import main as run_authoring

        project_root = get_project_root()
        operations_file = os.path.join(
            project_root, "data_from_checks_combo", "operations", "test.json")
        num_models, uids_models = get_operations_count_keys(operations_file)

        run_authoring(
            mode="combo",
            use_existing_rvt_res=self.config.get('USE_EXISTING_RVT_RES', False),
            uids_models=uids_models)

        return uids_models

    def _execute_compliance_checks(self, uids_models: Optional[List[str]]):
        """Execute code compliance checks for all combo models."""
        from Interfaces.pipeline.pre_check import main as pre_check
        from Interfaces.pipeline.run_check import main as run_check
        from Interfaces.pipeline.post_check import main as post_check

        models_dir = os.path.join(get_project_root(), "data_from_checks_combo", "models")
        ifc_files = get_ifc_files(models_dir=models_dir, target_filenames=uids_models)

        if not ifc_files:
            print(f"[acc] No IFC files found for the given uids_models: {uids_models}")
            return

        for model_file in ifc_files:
            if self.config.get('USE_EXISTING_ACC_RES', False):
                all_results_exist, _ = verify_acc_results_exist(model_file, combo_mode=True)
                if all_results_exist:
                    continue

            print(f"\n[acc] ============ Processing model: {model_file} ============")
            pre_check(model_filename=model_file, combo_mode=True)
            run_check()
            post_check(model_filename=model_file, combo_mode=True)

    def _extract_check_results(self, uids_models: Optional[List[str]]):
        """Extract compliance checking results for all combo models."""
        from Interfaces.pipeline.extract_check import main as extract_check

        extract_check(
            model_filename=None,
            uids_models=uids_models,
            ruleset_group_label=self.config.get('RULESET_GROUP_LABEL', '7'),
            use_existing_llm_res=self.config.get('USE_EXISTING_LLM_RES', False),
            combo_mode=True)


# ============================================================================
# MAIN FUNCTION
# ============================================================================

def main(test_name=None):
    """Main entry point for combo mode: single round of design revision."""

    # Load configuration
    config = get_project_config()
    if test_name:
        config['PROJECT_NAME'] = test_name

    print_project_config(config)

    try:
        set_openai_model(config.get('OPENAI_MODEL', 'gpt-4o-mini'))

        # Create combo pipeline
        pipeline = ComboPipeline(config)

        # Run single design revision round
        print("\n" + "="*80)
        print("[main] COMBO MODE: SINGLE DESIGN REVISION ROUND")
        print("="*80)
        with time_task("Combo Design Revision"):
            uids_models = pipeline.run_design_revision()

        if not uids_models:
            print(f"{YELLOW}[main] No models processed.{RESET}")
        else:
            print(f"\n[main] Combo revision completed. Processed {len(uids_models)} models.")

        print("\n" + "="*80)
        print("[main] COMBO REVISION COMPLETED SUCCESSFULLY!")
        print("="*80)

    except Exception as e:
        print(f"{RED}[main] Fatal error: {str(e)}{RESET}")
        raise
    finally:
        global_timer.print_summary()

# ============================================================================
# ENTRY POINT
# ============================================================================
if __name__ == "__main__":

    test_name = 'combination' #for testing..
     
    set_console_no_edit()
    try:
        config = get_project_config()
        project_name = test_name if test_name else config['PROJECT_NAME']

        with log_execution(
            test_name=project_name,
            log_base="engines_combo",
            ) as log_file:
            print(f"[entry] Logging to: {log_file}")
            main(test_name=test_name)

    finally:
        stop_console_monitor()
