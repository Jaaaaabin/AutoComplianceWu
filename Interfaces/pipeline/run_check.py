import os
import time
import ast
import psutil
import subprocess
from pathlib import Path 
from dotenv import load_dotenv
from Interfaces.utils import get_project_root, copy_file, print_step
from Interfaces.SolibriRegistryManager import SolibriRegistryManager

def load_solibri_settings():
    """
    Load Solibri 3D settings from environment variables.
    # TODO. tune the view parameters to collect more building elements, if needed.
    """
    return {
        "back-clip-distance": os.getenv("SOLIBRI_BACK_CLIP_DISTANCE", "100000.0"), # unit in milimeter
        "front-clip-distance": os.getenv("SOLIBRI_FRONT_CLIP_DISTANCE", "50000.0"), # unit in milimeter
        "height-of-eyes": os.getenv("SOLIBRI_HEIGHT_OF_EYES", "2500.0"), # unit in milimeter
        "field-of-view": os.getenv("SOLIBRI_FIELD_OF_VIEW", "35.0"), # unit in degree
    }

def update_solibri_3d_settings():
    """
    Update Solibri 3D settings using the registry manager.
    """
    solibri_manager = SolibriRegistryManager()
    settings = load_solibri_settings()
    solibri_manager.update_solibri_3d_settings(settings)
    # print("Solibri 3D settings updated.")

def get_batch_path():
    """
    Get the absolute path to the Solibri Autorun batch file.
    """
    batch_path_rela = ast.literal_eval(os.getenv("REL_PATH_BATCH", "[]"))
    return os.path.join(get_project_root(), *batch_path_rela)

def monitor_process(process):
    """
    Monitors a process until it exits.
    """
    try:
        while process.poll() is None:  # `poll()` returns None if process is still running
            # print(f"Process {process.pid} is still running...")
            time.sleep(5)  # Wait before checking again

        # print(f"Process {process.pid} has finished.")
    except Exception as e:
        print(f"Error monitoring process: {e}")

def run_batch(batch_file):
    """
    Runs the specified batch file and waits for it to complete.
    """
    try:
        batch_file = os.path.abspath(batch_file)
        
        # process = subprocess.run(batch_file, shell=True, check=True)
        process = subprocess.Popen(batch_file, shell=True)
        # print(f"Batch file '{batch_file}' executed successfully.")
        monitor_process(process)
        return 1
    
    except subprocess.CalledProcessError as e:
        print(f"Error: Batch file '{batch_file}' failed with error code {e.returncode}")
        return None
    
    except Exception as e:
        print(f"Unexpected error: {e}")
        return None

def wait_for_process_exit(process_name):
    
    print(f"\033[1m\033[92m [Solibri Execution] \033[0m {'running...'}")
    while any(proc.name().lower() == process_name.lower() for proc in psutil.process_iter()):
        time.sleep(1)

def cleanup_solibri_res_folders():
    """
    Delete .bcfzip, .json, .smc, and .log files in their respective checks_with_solibri/res subfolders before running Solibri.
    """
    project_root = get_project_root()
    res_dir = os.path.join(project_root, "checks_with_solibri", "res")
    patterns = [
        (os.path.join(res_dir, "bcfzip"), ".bcfzip"),
        (os.path.join(res_dir, "issues"), ".json"),
        (os.path.join(res_dir, "smc"), ".smc"),
        (os.path.join(res_dir, "logs"), ".log"),
    ]
    for folder, ext in patterns:
        if os.path.isdir(folder):
            for fname in os.listdir(folder):
                if fname.lower().endswith(ext):
                    try:
                        os.remove(os.path.join(folder, fname))
                    except Exception as e:
                        print(f"Warning: Could not delete {fname} in {folder}: {e}")

def main():
    """Main execution function for run solibri checks."""

    print_step()
    load_dotenv()

    # Cleanup result folders before running Solibri
    cleanup_solibri_res_folders()

    # Update Solibri settings
    update_solibri_3d_settings()

    # Get batch file path
    batch_path = get_batch_path()

    # Execute batch file
    success = run_batch(batch_path)

    # Waif until the solibri is fully processed
    print(f"\033[1m\033[92m [Solibri Execution] \033[0m {'started' if success else 'failed'}")
    wait_for_process_exit("Solibri.exe")
    print(f"\033[1m\033[92m [Solibri Execution] \033[0m {'completed'}")

if __name__ == "__main__":
    
    main()