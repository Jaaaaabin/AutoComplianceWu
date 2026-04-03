import os
import shutil
from Interfaces.utils import get_project_root, print_step

def get_all_ifc_models(models_dir):
    """
    Return a sorted list of all .ifc files in the models directory.
    """
    return sorted([
        f for f in os.listdir(models_dir)
        if f.lower().endswith('.ifc') and os.path.isfile(os.path.join(models_dir, f))
    ])

def copy_checking_results(project_path, model_name, combo_mode=False):
    """
    Copy checking results (model, bcfzip files, logs) from Solibri output to central folder,
    using the model name (without extension) as the subfolder.
    """
    # Sources
    res_root = os.path.join(project_path, "checks_with_solibri", "res")
    smc_source = os.path.join(res_root, "smc")
    bcfzip_source = os.path.join(res_root, "bcfzip")
    issues_source = os.path.join(res_root, "issues")

    # ==================== combo mode or not ====================
    data_folder = "data_from_checks_combo" if combo_mode else "data_from_checks"

    # Targets
    smc_target = os.path.join(project_path, data_folder, "res", "smc", model_name)
    bcfzip_target = os.path.join(project_path, data_folder, "res", "bcfzip", model_name)
    issues_target = os.path.join(project_path, data_folder, "res", "issues", model_name)

    def copy_folder_content(source_dir, target_dir, label):
        if os.path.isdir(source_dir):
            os.makedirs(target_dir, exist_ok=True)
            for filename in os.listdir(source_dir):
                src_file = os.path.join(source_dir, filename)
                dst_file = os.path.join(target_dir, filename)
                if os.path.isfile(src_file):
                    shutil.copy2(src_file, dst_file)
            print(f"{label} copied to model folder: {model_name}")
        else:
            print(f"{label} folder not found at: {source_dir}")

    copy_folder_content(smc_source, smc_target, "Solibri Models")
    copy_folder_content(bcfzip_source, bcfzip_target, "Bcfzip files")
    copy_folder_content(issues_source, issues_target, "Issues")

def main(
    model_filename=None,
    combo_mode=False,
    ):
    """
    If model_filename is provided, copy results for only that model to the corresponding subfolder.
    Otherwise, process all models in the directory.
    """
    print_step()
    
    try:

        project_root = get_project_root()
        # ==================== combo mode or not ====================
        models_dir = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "models")
        
        if model_filename:
            model_name = os.path.splitext(model_filename)[0]
            copy_checking_results(project_root, model_name, combo_mode)
        else:
            ifc_files = get_all_ifc_models(models_dir)
            for model_file in ifc_files:
                model_name = os.path.splitext(model_file)[0]
                copy_checking_results(project_root, model_name, combo_mode)
    except Exception as e:
        print(f"Error during results update: {e}")

if __name__ == "__main__":
    main()
