# ==================================================
# PYREVIT + REVIT API BOILERPLATE
# ==================================================
import clr
import System
import os
import sys
import json

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB import BuiltInCategory, FilteredElementCollector, FamilySymbol, FamilyInstance, ElementId

import revit_script_util
from revit_script_util import Output

sessionId = revit_script_util.GetSessionId()
uiapp = revit_script_util.GetUIApplication()
doc = revit_script_util.GetScriptDocument()
revitFilePath = revit_script_util.GetRevitFilePath()
revitFileName = os.path.basename(revitFilePath).replace('.rvt', '')  # used as key

# ==================================================
# LOGGING UTIL
# ==================================================
def log_separator(msg=None):
    Output("=" * 55)
    if msg:
        Output(msg)

def make_directory(path):
    """
    Create a directory if it does not exist.
    """
    if not os.path.exists(path):
        os.makedirs(path)
        Output("Created directory: {}".format(path))
    else:
        Output("Using existing directory: {}".format(path))
# ==================================================
# SETUP PATHS
# ==================================================
path_prj = r"H:\dev\CCDesignSupport" 
path_rel_lib = r"AuthoringInterface\extension\extensions.extension\earlydesign.tab\lib"
path_lib = os.path.join(path_prj, path_rel_lib)
if path_lib not in sys.path:
    sys.path.append(path_lib)

path_rel_data_ifc = r"data_from_checks\models"
path_data_ifc = os.path.join(path_prj, path_rel_data_ifc)

path_rel_data_design = r"data_from_checks\design"
path_data_design = os.path.join(path_prj, path_rel_data_design)
path_data_design_byfile = os.path.join(path_data_design, revitFileName)
make_directory(path_data_design_byfile)
log_separator(path_data_design_byfile)

# ==================================================
# LOAD CUSTOM MODULES
# ==================================================
from Tools.DesignRevisionCore import DesignRevisionExporter
from Tools.BuildingComponentDependency import ComponentDependencyExtractor
log_separator("Custom modules imported.")

# ==================================================
# START LOGIC
# ==================================================
msg_greetings = "This is a message from the author, Jiabin Wu! AInitialRun is being executed."
log_separator(msg_greetings)

# ==================================================
# EXPORT IFC
# ==================================================
exporter = DesignRevisionExporter(doc, path_data_ifc, verbose=False)
msg_ifc_exporter = exporter.ifc_exportation(ifc_version_string="IFC4")
log_separator(msg_ifc_exporter)

# # ==================================================
# # SAVE RVT
# # ==================================================
# msg_rvt_saver = exporter.save_document()
# log_separator(msg_rvt_saver)

# ==================================================
# GENERATE AND SAVE COMPONENT INSTANCES
# ==================================================
extractor = ComponentDependencyExtractor(doc, path_data_design_byfile)
extractor.generate_and_save_instances()
extractor.construct_and_save_relationships()
log_separator("ComponentDependencyExtractor steps completed.")

# # Example usage:
# # triggers = {"accessible": True, "adjacent": False}  # Only 'adjacent' will be skipped
# # construct_and_save_relationships(doc, datahandler, triggers=triggers)
# construct_and_save_relationships(doc)

