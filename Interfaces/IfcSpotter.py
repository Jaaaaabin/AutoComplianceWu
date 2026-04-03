import os
import shutil
import json
import ifcopenshell
from Interfaces.utils import get_project_root, get_ifc_files

class IfcDataExtractor:

    def __init__(self, model_path, output_path):

        try:
            self.model = ifcopenshell.open(model_path)
            self.ifc_file_name = os.path.basename(model_path)
            self.output_path = output_path

        except Exception as e:
            print(f"An error occurred: {e}")
    
    def extract_component_guids(self, ifc_type):

        # component guid for tracking the 'CREATED' components.
        results = []
        results = self.model.by_type(ifc_type)
        return results

    def extract_component_status(self, ifc_type, modification_type=None):
        
        # component guid for tracking the 'CREATED' components.
        results = []
        results = self.model.by_type(ifc_type)
        return results

class IfcSpotter:

    """
    A class to handle IFC file operations including collection, cleaning, and analysis.
    """
    
    def __init__(self, ifc_types=None, spotter_ref_num="0000.ifc"):

        """Initialize the IfcSpotter with project paths."""
        self.project_root = get_project_root()
        self.source_dir = os.path.join(self.project_root, 'res', 'solutions')
        self.target_dir = os.path.join(self.project_root, 'Frontend', 'data_vis_test')
        self.output_dir = os.path.join(self.project_root, 'Frontend', 'core', 'res')
        
        self.ifc_files = []
        self.ifc_types = ifc_types
        self.spotter_ref_num = spotter_ref_num

        self.all_results = {}  # Store all results in the class
        self.highlight_results = {}

    def _clean_target_directory(self):
        """
        Remove all IFC files from the target directory.
        """

        if os.path.exists(self.target_dir):
            for filename in os.listdir(self.target_dir):
                if filename.lower().endswith('.ifc'):
                    file_path = os.path.join(self.target_dir, filename)
                    try:
                        os.remove(file_path)
                        # print(f"Removed: {filename}")
                    except Exception as e:
                        print(f"Error removing {filename}: {e}")
        else:
            os.makedirs(self.target_dir, exist_ok=True)
            print(f"Created target directory: {self.target_dir}")
            
    def _copy_from_source_directory(self):
        """
        Copy all .ifc files from source directory to target directory in a flattened structure.
        All files are copied directly to target_dir without preserving folder hierarchy.
        """
        source_dir = self.source_dir
        target_dir = self.target_dir
        
        if os.path.isdir(source_dir):
            os.makedirs(target_dir, exist_ok=True)
            
            for root, dirs, files in os.walk(source_dir):
                # Copy only .ifc files
                for filename in files:
                    if filename.endswith('.ifc'):
                        src_file = os.path.join(root, filename)
                        dst_file = os.path.join(target_dir, filename)
                        shutil.copy2(src_file, dst_file)
                            
    def collect_ifc_files(self):
        """
        Collect IFC files from source directory to target directory.
        Cleans the target directory first.
        """

        print("=== IFC File Collection ===")
        print('Source:', get_ifc_files(self.source_dir), 'at\n', self.source_dir)
        # self._clean_target_directory()
        self._copy_from_source_directory()
        print('Target:', get_ifc_files(self.target_dir), 'at\n', self.target_dir)
       
        if self.spotter_ref_num in get_ifc_files(self.target_dir):
            self.ifc_files = [os.path.join(self.target_dir,f) for f in os.listdir(self.target_dir) if f.lower().endswith('.ifc')]
        else:
            raise FileNotFoundError("Initial model '0000.ifc' not found in target directory.")
    
    def extract_ifc_guids(self):
        """
        Extract GUIDs from all IFC files in the target directory.
        """
    
        print("===  IFC Data Collection ===")
        print(f"- Target IFC types: {self.ifc_types}")
        if not self.ifc_files:
            print("No IFC files found in target directory")
            return
        
        # Clear previous results
        self.all_results = {}
        
        for ifc_file in self.ifc_files:

            model_name = os.path.basename(ifc_file)
            # Extract the model number (e.g., "0000" from "0000.ifc")
            model_number = os.path.splitext(model_name)[0]
            model_path = os.path.join(self.target_dir, ifc_file)
            ifc_extractor = IfcDataExtractor(model_path=model_path, output_path=self.output_dir)
            
            # Initialize model results
            self.all_results[model_number] = {}
            
            for ifc_type in self.ifc_types:

                elements = ifc_extractor.extract_component_guids(ifc_type)
                # Extract GUIDs for this type
                guids = [element.GlobalId for element in elements]
                self.all_results[model_number][ifc_type] = guids

    def analyze_ifc_guids(self):
        """
        Analyze IFC GUIDs and create highlight results for visualization.
        """
        
        print("===  IFC Data Analysis ===")
        print(f"- Reference IFC file: {self.spotter_ref_num}")
        
        if not self.all_results:
            print("No IFC data found. Run extract_ifc_guids() first.")
            return
        
        # Clear previous highlight results
        self.highlight_results = {}
        
        # Get reference model number (e.g., "0000" from "0000.ifc")
        ref_model_number = os.path.splitext(self.spotter_ref_num)[0]
        
        # Initialize highlight results for all models
        for model_number in self.all_results.keys():
            self.highlight_results[model_number] = {
                "#ffff00": [None],  # Yellow for new elements
                "#0000ff": [None],  # Blue for modified elements  
                "#ff0000": [None]   # Red for deleted elements # TODO: consider use this to mark the fixed issues at the reference model.
            }
        
        # Process each model (except reference)
        for model_number in self.all_results.keys():
            if model_number == ref_model_number:
                # Reference model stays with default values
                continue
            
            # Get all GUIDs from current model
            current_guids = set()
            for ifc_type in self.ifc_types:
                if ifc_type in self.all_results[model_number]:
                    current_guids.update(self.all_results[model_number][ifc_type])
            
            # Get all GUIDs from reference model
            ref_guids = set()
            if ref_model_number in self.all_results:
                for ifc_type in self.ifc_types:
                    if ifc_type in self.all_results[ref_model_number]:
                        ref_guids.update(self.all_results[ref_model_number][ifc_type])
            
            # Find new GUIDs (in current but not in reference)
            new_guids = current_guids - ref_guids
            
            # Update highlight results for this model
            if new_guids:
                self.highlight_results[model_number]["#ffff00"] = list(new_guids)
            else:
                self.highlight_results[model_number]["#ffff00"] = [None]
        
        # Export highlight results to JSON
        json_filename = "map_visualization.json"
        json_path = os.path.join(self.output_dir, json_filename)
        
        try:
            with open(json_path, 'w') as json_file:
                json.dump(self.highlight_results, json_file, indent=2)
            print(f"Exported highlight results to: {json_path}")
        except Exception as e:
            print(f"Error exporting highlight results: {e}")
        
        return self.highlight_results