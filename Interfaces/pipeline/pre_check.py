import os
from Interfaces.utils import get_project_root, copy_file, print_step

def get_all_ifc_models(models_dir):
    """
    Return a sorted list of all .ifc files in the models directory.
    """
    return sorted([
        f for f in os.listdir(models_dir)
        if f.lower().endswith('.ifc') and os.path.isfile(os.path.join(models_dir, f))
    ])

def copy_ifc_model(project_path, model_filename, combo_mode=False):
    """
    Copy the given IFC model to Solibri's working directory as model.ifc.
    """
    
    target = os.path.join(project_path, "checks_with_solibri", "models", "model.ifc")

    # ==================== combo mode or not ====================
    source = os.path.join(project_path, "data_from_checks_combo" if combo_mode else "data_from_checks", "models", model_filename)

    copy_file(source, target, label=f"IFC model {model_filename}")

def main(
    model_filename=None,
    combo_mode=False,
    ):
    """
    If model_filename is provided, copy only that model to the Solibri working directory.
    The model_filename is assumed to be in the models directory (data_from_checks/models/).
    Otherwise, process all models in the directory.
    Returns the list of processed model filenames (without extension).
    """
    print_step()
    
    try:
        project_root = get_project_root()

        # ==================== combo mode or not ====================
        models_dir = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "models")

        if model_filename:

            # Single model mode: copy the specified model
            model_path = os.path.join(models_dir, model_filename)
            if not os.path.isfile(model_path):
                raise FileNotFoundError(f"Model file '{model_filename}' not found in models directory: {models_dir}")
            
            copy_ifc_model(project_path=project_root, model_filename=model_filename, combo_mode=combo_mode)
            print(f"\033[1m\033[92m [Data Update] \033[0m [SINGLE] IFC model {model_filename} successfully copied for checking.")
            return [os.path.splitext(model_filename)[0]]
        
        else:
            
            # All models mode: get list of all models (for reference only)
            ifc_files = get_all_ifc_models(models_dir)
            if not ifc_files:
                print(f"\033[1m\033[93m [Warning] \033[0m No IFC files found in models directory: {models_dir}")
                return []
            
            # Return all model names for reference (no copying done in this mode)
            processed_models = [os.path.splitext(model_file)[0] for model_file in ifc_files]
            print(f"\033[1m\033[94m [Info] \033[0m Found {len(ifc_files)} models in directory. PLEASE Use single model mode to copy specific models.")
            return processed_models
    except Exception as e:
        print(f"\033[1m\033[91m❌ Error during pre-check data update:\033[0m {e}")
        return []

if __name__ == "__main__":
    main()