import json
import shutil
import os
import sys
from pathlib import Path

# Add project root to Python path if not already there
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from Interfaces.utils import get_project_root
from config import get_project_config


def copy_files_by_rounds(json_path, source_folder, destination_folder):
    """
    Copy .ifc files based on UIDs and their decisions from JSON rounds into subfolders.
    For each round, creates ACCEPT, REJECT, and REVISE subfolders.
    
    Args:
        json_path (str): Path to the JSON file with rounds data
        source_folder (str): Source directory containing the .ifc files
        destination_folder (str): Destination directory where subfolders will be created
    
    Returns:
        dict: Summary of copied files per round and decision
    """
    # Load JSON data
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    # Get rounds data
    rounds = data.get('rounds', {})
    
    # Sort rounds by round number
    sorted_rounds = sorted(rounds.items(), key=lambda x: int(x[0]))
    
    print(f"\nFound {len(sorted_rounds)} rounds in JSON")
    
    summary = {}
    decision_types = ['ACCEPT', 'REJECT', 'REVISE']
    
    # Process each round
    for round_num_str, round_data in sorted_rounds:
        round_folder = os.path.join(destination_folder, round_num_str)
        
        # Create round folder if it doesn't exist
        os.makedirs(round_folder, exist_ok=True)
        
        # Get plan_nodes
        plan_nodes = round_data.get('plan_nodes', {})
        
        # Group UIDs by decision
        uids_by_decision = {decision: [] for decision in decision_types}
        for uid, node_data in plan_nodes.items():
            decision = node_data.get('overall_decision', 'REJECT')
            if decision in uids_by_decision:
                uids_by_decision[decision].append(uid)
        
        # Create decision subfolders only if they have UIDs
        decision_folders = {}
        for decision in decision_types:
            if len(uids_by_decision[decision]) > 0:
                decision_folder = os.path.join(round_folder, decision)
                os.makedirs(decision_folder, exist_ok=True)
                decision_folders[decision] = decision_folder
        
        round_summary = {decision: {'total': 0, 'success': [], 'failed': []} 
                        for decision in decision_types}
        
        print(f"\n{'='*60}")
        print(f"Round {round_num_str}: Processing {len(plan_nodes)} nodes")
        for decision in decision_types:
            print(f"  {decision}: {len(uids_by_decision[decision])} nodes")
        print(f"{'='*60}")
        
        # Process each decision type
        for decision in decision_types:
            uids = uids_by_decision[decision]
            round_summary[decision]['total'] = len(uids)
            
            if len(uids) > 0:
                print(f"\n  Processing {decision}:")
                
                for uid in uids:
                    # Look for .ifc files with this UID in the source folder
                    found = False
                    
                    # Search for .ifc files containing the UID
                    ifc_pattern = f"{uid}.ifc"
                    matching_files = list(Path(source_folder).glob(ifc_pattern))
                    
                    # If exact match not found, try wildcard pattern
                    if not matching_files:
                        ifc_pattern = f"*{uid}*.ifc"
                        matching_files = list(Path(source_folder).glob(ifc_pattern))
                    
                    if matching_files:
                        for source_file in matching_files:
                            try:
                                dest_path = os.path.join(decision_folders[decision], source_file.name)
                                shutil.copy2(source_file, dest_path)
                                round_summary[decision]['success'].append(source_file.name)
                                print(f"    ✓ Copied: {source_file.name}")
                                found = True
                            except Exception as e:
                                round_summary[decision]['failed'].append(f"{source_file.name} (error: {str(e)})")
                                print(f"    ✗ Error: {source_file.name} - {str(e)}")
                    
                    if not found:
                        round_summary[decision]['failed'].append(f"{uid}.ifc (not found)")
                        print(f"    ✗ Not found: {uid}.ifc")

# Example usage
if __name__ == "__main__":

    config = get_project_config()
    plot_project_name = config.get('PROJECT_NAME', 'Error')
    
    try: 
        # Point to the directory relative to script location
        res_dir = Path(os.path.join(get_project_root(), 'res', 'engines', plot_project_name))
        json_file = res_dir / "graph_export.json"

        des_dir = Path(os.path.join(get_project_root(), 'res', 'solutions', plot_project_name))
        os.makedirs(des_dir, exist_ok=True)
        
        source_directory = r"H:\dev\CCDesignSupport\data_from_checks\models"  # Folder containing the model files
        
        print("Starting file copy process...")        
        print(f"Destination: {des_dir}")
        summary = copy_files_by_rounds(json_file, source_directory, des_dir)

    except FileNotFoundError as e:
        print(f"\n✗ Error: {e}")
        print("Please check that the paths are correct.")