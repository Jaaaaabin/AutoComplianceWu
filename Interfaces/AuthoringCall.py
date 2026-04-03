"""
AuthoringCall.py
----------------
Foundation module for Revit model authoring workflow.
Contains core classes for model duplication and batch processing.
"""

from pathlib import Path
import shutil
import subprocess
from Interfaces.utils import get_project_root

class AuthoringEnumerator:

    def __init__(self, ini_design, output_dir):
        # Ensure inputs are Path objects
        self.ini_design = Path(ini_design) if not isinstance(ini_design, Path) else ini_design
        self.output_dir = Path(output_dir) if not isinstance(output_dir, Path) else output_dir

        # Validate that ini_design is a file
        if not self.ini_design.exists() or not self.ini_design.is_file():
            raise FileNotFoundError("Initial design file does not exist or is not a file: {}".format(self.ini_design))

        # Create output directory if needed
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.rule_results = {}

    def duplicate_ini_design(
        self,
        uids_models=[], duplicate_log_file=None, overwrite=False):

        """
        Duplicates the ini_design file into output_dir for each uid in uids_models.

        Parameters:
            uids_models (list): List of UIDs used as file names.
            duplicate_log_file (Path, optional): Path to log file. If None, uses default.
            overwrite (bool): If True, silently overwrite existing files (default).
                              If False, skip copying if file exists but still append to written_paths.
        """

        ext = self.ini_design.suffix  # Preserve file extension
        written_paths = []

        for uid in uids_models:
            file_name = "{}{}".format(uid, ext)
            dest_path = self.output_dir / file_name
            if not overwrite and dest_path.exists():
                print("Skipped (already exists):", dest_path)
            else:
                shutil.copy2(self.ini_design, dest_path)
                print("Created:", dest_path)
            written_paths.append(str(dest_path.resolve()))

        # Only write to log file if explicitly requested
        if duplicate_log_file is not None:
            duplicate_log_file = Path(duplicate_log_file)
            with open(duplicate_log_file, 'w', encoding='utf-8') as f:
                for path in written_paths:
                    f.write(path + '\n')
            print("Log written to:", duplicate_log_file)

    def duplicate_and_update_list(
        self,
        ifc_folder,
        file_config_list,
        use_existing_rvt_res=False,
        uids_models=[],
        duplicate_log_file=None):
        """
        Duplicates the ini_design file and updates the authoring_model_list.txt file.
        This is a convenience method that combines duplication with list file management.
        
        Parameters:
            num_count (int): Number of copies to make.
            num_start (int): Starting number for file naming (default: 1). Must be between 1 and 1000.
            duplicate_log_file (Path, optional): Path to log file. If None, uses default.
        """
        # Perform the duplication
        self.duplicate_ini_design(uids_models=uids_models, duplicate_log_file=duplicate_log_file)
    
        # Ensure the config directory exists
        file_config_list.parent.mkdir(parents=True, exist_ok=True)

        existing_uids_models = []
        if use_existing_rvt_res:
            ifc_folder = Path(ifc_folder)
            if not ifc_folder.exists() or not ifc_folder.is_dir():
                raise FileNotFoundError("IFC folder does not exist or is not a directory: {}".format(ifc_folder))
            for ifc_file in ifc_folder.glob("*.ifc"):
                existing_uids_models.append(ifc_file.stem)
            print(f"Found {len(existing_uids_models)} existing IFC models in {ifc_folder}")

        # Write the list to the config file
        with open(file_config_list, 'w', encoding='utf-8') as f:
            # new
            for uid in uids_models:
                if uid in existing_uids_models:
                    continue
                file_name = "{}{}".format(uid, self.ini_design.suffix)
                model_path = self.output_dir / file_name
                f.write(str(model_path.resolve()) + '\n')
        
        print(f"Authoring model list updated: {file_config_list}")

class AuthoringBatchRunner:

    def __init__(self, settings_file, exe_path=None):
        """
        Initializes the batch runner.

        Parameters:
            settings_file (str or Path): Path to the .json settings file.
            exe_path (str or Path): Path to BatchRvt.exe. Defaults to standard LOCALAPPDATA path.
        """
        default_exe_path = Path.home() / "AppData/Local/RevitBatchProcessor/BatchRvt.exe"
        self.exe_path = Path(exe_path) if exe_path else default_exe_path
        self.settings_file = Path(settings_file) if settings_file else None

        if not self.exe_path.exists():
            raise FileNotFoundError("BatchRvt.exe not found at {}".format(self.exe_path))
        if not self.settings_file or not self.settings_file.exists():
            raise FileNotFoundError("Settings file not found: {}".format(self.settings_file))

    def run(self, verbose=True):
        """
        Runs BatchRvt.exe with the specified settings file.

        Parameters:
            verbose (bool): Whether to print output (default: True).
        """
        command = [
            str(self.exe_path),
            "--settings_file",
            str(self.settings_file)
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=not verbose,
                text=True,
                check=True
            )
            if verbose:
                print(result.stdout)
        except subprocess.CalledProcessError as e:
            print("[ERROR] BatchRvt.exe failed.")
            if e.stderr:
                print(e.stderr)
            raise