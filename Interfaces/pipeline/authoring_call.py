import os
from pathlib import Path
from Interfaces.AuthoringCall import AuthoringEnumerator, AuthoringBatchRunner

from Interfaces.utils import get_project_root, print_step
from Interfaces.utils import BLUE, RESET

def main(
    ini_file=None,
    output_folder=None,
    use_existing_rvt_res=True,
    ifc_folder=None,
    uids_models=[],
    mode="batch"
):
    print_step()
    
    project_root = get_project_root()
    
    # Set default paths if not provided
    if ini_file is None:
        ini_file = Path(project_root) / "data" / "0000.rvt"
    if output_folder is None:
        output_folder = Path(project_root) / "data" / "authoring"
    if ifc_folder is None:
        ifc_folder = Path(project_root) / "data_from_checks" / "models"

    # Convert to Path objects for consistency
    ini_file = Path(ini_file)
    output_folder = Path(output_folder)

    if mode == "ini":

        # INI mode: Use AInitialRvt.Settings.json for initial processing
        settings_file = Path(project_root) / "AuthoringInterface" / "config" / "AInitialRvt.Settings.json"
        
        try:
            print("{}[Authoring]{} Running in INI mode with settings: {}".format(BLUE, RESET, settings_file))
            if not os.path.exists(settings_file):
                raise FileNotFoundError(f"Settings file not found: {settings_file}")
            
            # Intial Running always uses the AInitialRvt.Settings.json.
            runner = AuthoringBatchRunner(settings_file=settings_file)
            runner.run()
            print(f"[Authoring] INI mode batch processing completed.")
        except Exception as e:
            print(f"[ERROR] Authoring workflow failed (INI mode): {e}")
            raise
        return
    
    elif mode == "batch":
        
        # Batch mode: Use BatchRvt.Settings.json for processing multiple models
        settings_file = Path(project_root) / "AuthoringInterface" / "config" / "BatchRvt.Settings.json"
        file_config_list = Path(get_project_root()) / "AuthoringInterface" / "config" / "authoring_model_list.txt"

        try:
            # Step 0: Validate and fix paths in settings file
            if not os.path.exists(settings_file):
                raise FileNotFoundError(f"Settings file not found: {settings_file}")
            print(f"[Authoring] Path validation completed.")
            
            # Step 1: Duplicate models and update authoring model list
            print(f"[Authoring] Starting model duplication and list update...")
            authoring_enumerator = AuthoringEnumerator(ini_file, output_folder)
            authoring_enumerator.duplicate_and_update_list(
                ifc_folder=ifc_folder,
                file_config_list=file_config_list,
                use_existing_rvt_res=use_existing_rvt_res,
                uids_models=uids_models,
                )
            print(f"[Authoring] Model duplication and list update completed.")
            
            # Step 2: Run batch processing
            print("{}[Authoring]{} Starting batch processing...".format(BLUE, RESET))
            runner = AuthoringBatchRunner(settings_file=settings_file)
            runner.run()
            print(f"[Authoring] Batch processing completed.")
            
        except Exception as e:
            print(f"[ERROR] Authoring workflow failed: {e}")
            raise
    
    elif mode == "combo":

        # Combo mode: Use BatchRvt.Settings.json for processing multiple models
        settings_file = Path(project_root) / "AuthoringInterface" / "config" / "ComboBatchRvt.Settings.json"
        file_config_list = Path(get_project_root()) / "AuthoringInterface" / "config" / "authoring_model_list_combo.txt"

        # Set total different default folders for combo mode to avoid confusion with batch mode results
        output_folder = Path(project_root) / "data" / "authoring_combo"
        ifc_folder = Path(project_root) / "data_from_checks_combo" / "models"
        
        try:
            # Step 0: Validate and fix paths in settings file
            if not os.path.exists(settings_file):
                raise FileNotFoundError(f"Settings file not found: {settings_file}")
            print(f"[Authoring] Path validation completed.")
            
            # Step 1: Duplicate models and update authoring model list
            print(f"[Authoring] Starting model duplication and list update...")
            
            authoring_enumerator = AuthoringEnumerator(ini_file, output_folder)
            authoring_enumerator.duplicate_and_update_list(
                ifc_folder=ifc_folder,
                file_config_list=file_config_list,
                use_existing_rvt_res=use_existing_rvt_res,
                uids_models=uids_models,
                )
            print(f"[Authoring] Model duplication and list update completed.")
            
            # Step 2: Run batch processing
            print("{}[Authoring]{} Starting batch processing...".format(BLUE, RESET))
            runner = AuthoringBatchRunner(settings_file=settings_file)
            runner.run()
            print(f"[Authoring] Batch processing completed.")
            
        except Exception as e:
            print(f"[ERROR] Authoring workflow failed: {e}")
            raise
    else:
        raise ValueError(f"Invalid mode specified: {mode}. Use 'ini', 'batch', or 'combo'.")
    

if __name__ == "__main__":
    main()