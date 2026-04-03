import os
import shutil
import json
from datetime import datetime
from pathlib import Path
import filecmp

# Enable ANSI color support in Windows CMD
os.system("")

# ANSI color codes for better visibility
RED = "\033[91m"
YELLOW = "\033[93m"
GREEN = "\033[92m"
BLUE = "\033[94m"
BOLD = "\033[1m"
RESET = "\033[0m"

def update_dev_tab_datahandler(
    tab_dir, res_dir, res_inter_dir, res_ifc_dir, data_result_handler_dir, index_ini=True):
    """
    Updates the datahandler.json file in a .tab directory with error handling.
    """
    if index_ini:
        model_index = 0

    try:
        # Check if tab_dir is a valid .tab directory
        if not tab_dir.is_dir():
            raise FileNotFoundError(f"Directory not found: {tab_dir}")

        if tab_dir.suffix != '.tab':
            raise ValueError(f"Invalid directory type: {tab_dir} (Expected '.tab' suffix)")

        # Data to be written
        data = {
            "index": model_index,
            "path_result_data_handler": str(data_result_handler_dir),
            "path_rvt_result": str(res_dir),
            "path_rvt_inter_result": str(res_inter_dir),
            "path_ifc_result": str(res_ifc_dir),
            "time_last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        tab_datahandler = tab_dir / 'datahandler.json'

        # Read existing data if file exists
        existing_data = {}
        if tab_datahandler.exists():
            try:
                existing_data = json.loads(tab_datahandler.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                print(f"{BOLD}{YELLOW}[Warning]{RESET} Invalid JSON format in {tab_datahandler}. Overwriting with new data.")
            except Exception as e:
                print(f"{BOLD}{RED}[Error]{RESET} Unable to read {tab_datahandler}: {e}")
                return

        # Update only if data has changed
        if existing_data != data:
            try:
                tab_datahandler.write_text(json.dumps(data, indent=4), encoding="utf-8")
                print(f"{BOLD}{GREEN}[Updated]{RESET} {tab_datahandler}")
            except Exception as e:
                print(f"{BOLD}{RED}[Error]{RESET} Failed to write to {tab_datahandler}: {e}")

    except FileNotFoundError as e:
        print(f"{BOLD}{RED}[Error]{RESET} {e}")
    except ValueError as e:
        print(f"{BOLD}{RED}[Error]{RESET} {e}")
    except Exception as e:
        print(f"{BOLD}{RED}[Unexpected Error]{RESET} {e}")

def update_pyrevit_with_files_optimized(src_dir, dest_dir, file_filter=None):
    """ 
    Synchronizes files between src_dir and dest_dir.
    - Clears outdated content in dest_dir before copying.
    - Supports file filtering to include only specific files.
    - Recursively handles multi-level directories.
    - Uses file comparison to avoid unnecessary copies.
    """

    src_dir, dest_dir = Path(src_dir), Path(dest_dir)
    
    # Ensure the destination directory exists
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Get current content of source and destination directories
    src_items = {item.name for item in src_dir.iterdir()}
    dest_items = {item.name for item in dest_dir.iterdir()}

    # Identify items to remove (present in dest but not in src or not in the filter)
    items_to_remove = dest_items - src_items if not file_filter else dest_items - set(file_filter)

    # Remove outdated files/folders
    for item in items_to_remove:
        item_path = dest_dir / item
        try:
            if item_path.is_dir():
                shutil.rmtree(item_path)  # Remove entire directory
            else:
                item_path.unlink()  # Remove file
            print(f"{BOLD}{RED}[Removed]{RESET} {item_path}")
        except Exception as e:
            print(f"{BOLD}{RED}[Error Removing]{RESET} {item_path}: {e}")

    # Synchronize files and directories
    for item in src_dir.iterdir():
        if file_filter and item.name not in file_filter:
            continue  # Skip files not in the specified list

        dest_file = dest_dir / item.name

        if item.is_dir():
            update_pyrevit_with_files_optimized(item, dest_file, file_filter)  # Recursive sync for subfolders
        elif item.is_file():
            try:
                # Copy only if file is missing or different
                if not dest_file.exists() or not filecmp.cmp(item, dest_file, shallow=False):
                    shutil.copy2(item, dest_file)
                    print(f"{BOLD}{BLUE}[Copied]{RESET} {item} → {dest_file}")
            except Exception as e:
                print(f"{BOLD}{RED}[Error Copying]{RESET} {item} → {dest_file}: {e}")
                
# def get_pyRevit_dirs(file_path):
#     """ Returns a dictionary of pyRevit project directories """
#     button_dir = Path(file_path).resolve().parent
#     panel_dir = button_dir.parent
#     tab_dir = panel_dir.parent

#     return {
#         'button': str(button_dir),
#         'panel': str(panel_dir),
#         'tab': str(tab_dir),
#     }