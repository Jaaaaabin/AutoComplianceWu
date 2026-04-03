from pathlib import Path 
from dotenv import load_dotenv
from Interfaces.IfcSpotter import IfcSpotter
from Interfaces.utils import get_project_root, get_ifc_files, print_step


def main():

    """Main function to demonstrate IfcSpotter usage."""
    print_step()

    # Define IFC types to analyze
    # ifc_types = ['IfcWall', 'IfcDoor', 'IfcWindow', 'IfcSlab']
    ifc_types = ['IfcStair', 'IfcDoor', 'IfcWall']

    spotter = IfcSpotter(ifc_types=ifc_types)
    spotter.collect_ifc_files()
    spotter.extract_ifc_guids()
    spotter.analyze_ifc_guids()

    print("\n=== Analysis Complete ===")
    
    
    # # Print summary
    # if results:
    #     print("\n=== Summary ===")
    #     for filename, file_results in results.items():
    #         print(f"\n{filename}:")
    #         for ifc_type, guids in file_results.items():
    #             print(f"  {ifc_type}: {len(guids)} elements")

