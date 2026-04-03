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

# ==================================================
# SETUP PATHS
# ==================================================
path_deploy_tab = r"C:\dev\phd\earlySupport\CCDesignSupport\AuthoringInterface\extension\extensions.extension\earlydesign.tab"
path_deploy_extension = '\\'.join(path_deploy_tab.split('\\')[:-4])
path_datahandler = os.path.join(path_deploy_tab, 'datahandler.json')
path_lib = os.path.join(path_deploy_tab, 'lib')
if path_lib not in sys.path:
    sys.path.append(path_lib)

# ==================================================
# LOAD CUSTOM MODULES
# ==================================================
from Tools.DesignRevisionCore import DesignRevisionExporter

# ==================================================
# START LOGIC
# ==================================================
msg_greetings = "This is a message from the author, Jiabin Wu! AInitialRun is being executed." 
log_separator(msg_greetings)

# generate the graphs...

# ==================================================
# EXPORT IFC
# ==================================================
exporter = DesignRevisionExporter(doc, path_datahandler, verbose=False)
msg_ifc_exporter = exporter.ifc_exportation(ifc_version_string="IFC4")
log_separator(msg_ifc_exporter)