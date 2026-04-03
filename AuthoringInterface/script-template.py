# -*- coding: utf-8 -*-
__title__ = "XX XXX"
__doc__ = """XX XX XX using pyRevit"""

# IMPORT - Regular 
# ==================================================
#
import os
import clr
import sys
import json
import traceback

# IMPORT - Autodesk Revit Classes
# ==================================================
# 
import Autodesk
from Autodesk.Revit.DB import Transaction

# IMPORT - Autodesk Path and References
# ==================================================
# 
doc     = __revit__.ActiveUIDocument.Document
uidoc   = __revit__.ActiveUIDocument
app     = __revit__.Application

revit_install_path = r"C:\Program Files\Autodesk\Revit" + str(app.VersionNumber)
sys.path.append(revit_install_path)

if os.path.exists(revit_install_path) and revit_install_path not in sys.path:
    sys.path.append(revit_install_path)

clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

# from Autodesk.Revit.DB import BRepBuilderSurfaceGeometry, BRepBuilder, BRepType
# from Autodesk.Revit.DB import Solid, Plane, CurveLoop, PlanarFace, CylindricalFace, RevolvedFace, RuledFace

# Customized Modules
# ==================================================
#

##############################
# Write the embedded functions here [to be filled]
##############################

# SETUP - paths + data handler
# ==================================================
# 
path_deploy_script = __file__  # get the local directory of the pyRevit script.
path_deploy_tab = '\\'.join(path_deploy_script.split('\\')[:-3])  # 3 hierarchy backward in the fixed structure.
path_deploy_extension = '\\'.join(path_deploy_tab.split('\\')[:-4])  # 4 hierarchy backward in the fixed structure.
path_datahandler = os.path.join(path_deploy_tab, 'datahandler.json')
with open(path_datahandler, 'r') as file:
    datahandler = json.load(file)

# TRANSACTION
# ==================================================
#
t = Transaction(doc, __title__)
t.Start()
# --------------------------------------------------

# ACTIONS
# ==================================================
#
try:

    ##############################
    # Write the executions here [to be filled]
    ##############################

    t.Commit()

except Exception as e:

    tb = traceback.format_exc()

    print("Error during export:", e)
    print("Traceback details:\n", tb)

    t.RollBack()

finally:
    print("Extraction process finished.")
