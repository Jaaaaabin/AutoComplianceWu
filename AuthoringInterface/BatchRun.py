# ==================================================
# PYREVIT + REVIT API BOILERPLATE
# ==================================================
import clr
import System
import os
import sys
import json
import time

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
    Output("= = " * 5)
    if msg:
        Output(msg)
    Output("= = " * 5)
        
def timed(fn):
    """Decorator: prints execution time of the wrapped function."""
    def wrapper(*args, **kwargs):
        t0 = time.time()
        result = fn(*args, **kwargs)
        Output("[TIMER] {}: {:.3f}s".format(fn.__name__, time.time() - t0))
        return result
    wrapper.__name__ = fn.__name__
    return wrapper

def make_directory(path):
    """
    Create a directory if it does not exist.
    """
    Output("=" * 55)
    if not os.path.exists(path):
        os.makedirs(path)
    #     Output("[INFO-BatchRun] Created directory: {}".format(path))
    # else:
    #     Output("[INFO-BatchRun] Using existing directory: {}".format(path))

# ==================================================
# SETUP PATHS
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

path_rel_data_operation = r"data_from_checks\operations"
path_data_operation = os.path.join(path_prj, path_rel_data_operation)
path_instruction_json = os.path.join(path_data_operation, "operations_final.json")

# ==================================================
# LOAD CUSTOM MODULES
# ==================================================
from Tools.DesignRevisionCore import DesignRevisionCore, DesignRevisionExporter

# ==================================================
# LOAD REVISION INSTRUCTIONS FROM JSON
# ==================================================
def load_instruction_data(
    json_path, filename_key):

    if not os.path.exists(json_path):
        raise Exception("[ERROR] Instruction file not found: {}".format(json_path))
    with open(json_path, 'r') as f:
        all_instructions = json.load(f)
    if filename_key not in all_instructions:
        raise Exception("[ERROR] No revision instructions found for file: {}".format(filename_key))
    return all_instructions[filename_key]

def parse_param(value):
    
    if isinstance(value, str) and value.isdigit(): 
        # ElementId represented in 'string' number.
        return ElementId(int(value))

    elif isinstance(value, int):
        # additional parameters currently only in int.
        return value
    
    return value

@timed
def task_register_run(core_obj, tasks):

    for task in tasks:

        parsed_params = {k: parse_param(v) for k, v in task['params'].items()}
        core_obj.register_design_changes({
            "component_category": task["component_category"],
            "change_operation": task["change_operation"],
            "params": parsed_params
        })

    msg_revision_execution = core_obj.run_registered_actions()
    return msg_revision_execution

@timed
def task_save_rvt(exporter):
    return exporter.save_any_time(path=revitFilePath)

@timed
def task_export_ifc(exporter):
    return exporter.ifc_exportation(ifc_version_string="IFC4")

# ==================================================
# START LOGIC
# ==================================================
revision_tasks = load_instruction_data(path_instruction_json, revitFileName)
revision_core = DesignRevisionCore(doc, verbose=True)

msg_revision_execution = task_register_run(revision_core, revision_tasks)
log_separator(msg_revision_execution)

# ==================================================
# SAVE RVT
# ==================================================
exporter = DesignRevisionExporter(doc, path_data_ifc, verbose=False)

msg_rvt_saver = task_save_rvt(exporter)
log_separator(msg_rvt_saver)

msg_ifc_exporter = task_export_ifc(exporter)
log_separator(msg_ifc_exporter)