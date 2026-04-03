# -*- coding: utf-8 -*-

# - - - - - - - - - - - - - 
## import revit api bases
import os
import clr
clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')

from Autodesk.Revit.DB import Wall, WallType, Line, XYZ, LocationCurve, LocationPoint, Floor, FloorType, CurveLoop
from Autodesk.Revit.DB.Structure import StructuralType
from Autodesk.Revit.DB import ElementMulticategoryFilter, FilteredElementCollector, BuiltInCategory, BuiltInParameter
from System.Collections.Generic import *

# from GeometryHelper import refresh_floor_location # TODO
from GeneralSettings import convert_internal_units, location_to_XYZPoints


def get_elements_by_ifcguids(doc, identity_IfcGuids=None, element_category=None):
    
    if identity_IfcGuids is None:
        return 'Please enter a IfcGUID or a list of IfcGUIDs.'

    if element_category is None:
        element_category = [
            BuiltInCategory.OST_Walls,
            BuiltInCategory.OST_StructuralColumns
        ]
        # Note: There's issues with BuiltInCategory.OST_Windows, BuiltInCategory.OST_Doors

    multiFilter = ElementMulticategoryFilter(List[BuiltInCategory](element_category))
    scope_elements = FilteredElementCollector(doc).WherePasses(multiFilter).WhereElementIsNotElementType().ToElements()
    
    # Create a dictionary to map IfcGUIDs to elements
    scope_element_dict = {elem.GetParameters("IfcGUID")[0].AsString(): elem for elem in scope_elements}

    if isinstance(identity_IfcGuids, list):
        # Return elements matching the list of IfcGUIDs
        target_elements = [scope_element_dict[guid] for guid in identity_IfcGuids if guid in scope_element_dict]
    else:
        # Return the element matching the single IfcGUID
        target_elements = [scope_element_dict.get(identity_IfcGuids)] if identity_IfcGuids in scope_element_dict else []

    return target_elements

def create_one_st_column(doc, location_point, family_symbol, level_id):

    # NewFamilyInstance Method (XYZ, FamilySymbol, Level, StructuralType)
    st_column = doc.Create.NewFamilyInstance(location_point, family_symbol, level_id, StructuralType.Column)
    return st_column

def create_one_st_wall(doc, curve, wall_type_id, level_id, height):

    # Create Method (Document, Curve, ElementId, ElementId, Double, Double, Boolean, Boolean)
    st_wall = Wall.Create(doc, curve, wall_type_id, level_id, height, 0, True, True)
    return st_wall

def create_one_ns_wall(doc, curve, wall_type_id, level_id, height):

    # Create Method (Document, Curve, ElementId, ElementId, Double, Double, Boolean, Boolean)
    ns_wall = Wall.Create(doc, curve, wall_type_id, level_id, height, 0, True, False)
    return ns_wall

def create_one_ct_wall(doc, curve, wall_type_id, level_id, height):

    # Create Method (Document, Curve, ElementId, ElementId, Double, Double, Boolean, Boolean)
    ct_wall = Wall.Create(doc, curve, wall_type_id, level_id, height, 0, True, False)
    return ct_wall

# def create_one_slab(doc, slab_location, floor_type_id, level_id):
    
#     # here todo.
#     continuous_floor_slab_location = refresh_floor_location(slab_location)

#     curve_loop = CurveLoop()
#     for lc in continuous_floor_slab_location:
#         lc_pt1, lc_pt2 = location_to_XYZPoints(lc)
#         floor_slab_line = Line.CreateBound(lc_pt1, lc_pt2)
#         curve_loop.Append(floor_slab_line)

#     curve_loops = List[CurveLoop]()
#     curve_loops.Add(curve_loop)
#     new_floor = Floor.Create(doc, curve_loops, floor_type_id, level_id)

def create_column_type(doc, base_name_key, new_dimensions, new_key):

    # Find the base column type to duplicate
    collector = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_StructuralColumns).WhereElementIsElementType().ToElements()
    base_column_type = None
    new_name = "-".join(
        (new_key, str(new_dimensions["Length"]), str(new_dimensions["Width"]), str(new_dimensions["Thickness"])))

    # Match the basis
    for column_type in collector:
        column_type_name = column_type.Name.AsString() if hasattr(column_type, 'Name') else column_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if base_name_key in column_type_name:
            base_column_type = column_type
            break
    
    # Duplicate the base column type
    new_column_type = base_column_type.Duplicate(new_name)

    # Reset the column dimensions 
    for k, v in new_dimensions.items():
        column_param = new_column_type.LookupParameter(k)
        if column_param:
            column_param.Set(v)

    return new_column_type

def create_slab_type(doc, base_name_key, new_parameter):

    # Get the Name for the new slab type.
    new_name = 'Dalle-' + base_name_key + '-' + str(new_parameter)  # new_parameter: real thickness value for the first core layer.
    new_parameter = convert_internal_units(new_parameter, get_internal=True)

    # Get the slab type as basis.
    base_slab_type = None
    collector = FilteredElementCollector(doc).OfClass(FloorType).WhereElementIsElementType().ToElements()
    
    # Match the basis slab type.
    for slab_type in collector:
        slab_type_name = slab_type.Name.AsString() if hasattr(slab_type, 'Name') else slab_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if base_name_key in slab_type_name:
            base_slab_type = slab_type
            break
    
    # Duplicate the base slab type
    new_slab_type = base_slab_type.Duplicate(new_name)
    
    # Query the CompoundStructure and its layers.
    compound_structure = new_slab_type.GetCompoundStructure()
    layers = compound_structure.GetLayers()
    
    # Change only the First Core Layer with FirstCoreLayerIndex
    core_layer_index = compound_structure.GetFirstCoreLayerIndex()
    compound_structure.SetLayerWidth(core_layer_index, new_parameter)
    
    new_slab_type.SetCompoundStructure(compound_structure)
    
    return new_slab_type

# Compound Layer Structure: https://thebuildingcoder.typepad.com/blog/2012/03/updating-wall-compound-layer-structure.html

def create_wall_type(doc, base_name_key, new_parameter, st_ns_ct='', set_multi_layers=False):
    
    # Get the Name for the new wall type.
    if set_multi_layers:
        new_name = 'MurPlus-' + base_name_key + '-' + st_ns_ct + '-' + str(new_parameter) # new_parameter: scaler for all layer widths.
    else:
        # new_parameter is real value.
        new_name = 'Mur-' + base_name_key + '-' + st_ns_ct + '-' + str(new_parameter) # new_parameter: real width value for the first core layer.
        new_parameter = convert_internal_units(new_parameter, get_internal=True)

    # Get the wall type as basis. 
    base_wall_type = None
    collector = FilteredElementCollector(doc).OfClass(WallType).WhereElementIsElementType().ToElements()
    
    # Match the basis wall type.
    for wall_type in collector:
        wall_type_name = wall_type.Name.AsString() if hasattr(wall_type, 'Name') else wall_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if base_name_key in wall_type_name:
            base_wall_type = wall_type
            break
    
    # Duplicate the base wall type
    new_wall_type = base_wall_type.Duplicate(new_name)
    
    if st_ns_ct == 'ct':
        
        return new_wall_type
    
    else:
        # Query the CompoundStructure and its layers.
        compound_structure = new_wall_type.GetCompoundStructure()
        layers = compound_structure.GetLayers()
        
        if set_multi_layers:

            # Change all layers proportionally.
            for index, lay in enumerate(layers):
                mat_id   = lay.MaterialId
                width_feet = lay.Width
                compound_structure.SetLayerWidth(index, width_feet*new_parameter)

                # width_meter = width_feet * 0.3048
                # if mat_id == ElementId(-1):  #lementId(-1) Means None
                #     mat_name = None
                # else:
                #     mat      = doc.GetElement(mat_id)
                #     mat_name = mat.Name
        else:
            # Change only the First Core Layer with FirstCoreLayerIndex
            core_layer_index = compound_structure.GetFirstCoreLayerIndex()
            compound_structure.SetLayerWidth(core_layer_index, new_parameter)
        
        new_wall_type.SetCompoundStructure(compound_structure)
        
        return new_wall_type

# # this works.
# def create_multilayer_wall_type(doc, base_name_key, new_width, new_name):
    
#     collector = FilteredElementCollector(doc).OfClass(WallType).WhereElementIsElementType().ToElements()
#     base_wall_type = None
    
#     # Match the basis
#     for wall_type in collector:
#         wall_type_name = wall_type.Name.AsString() if hasattr(wall_type, 'Name') else wall_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
#         if base_name_key in wall_type_name:
#             base_wall_type = wall_type
#             break
    
#     # Duplicate the base wall type
#     new_wall_type = base_wall_type.Duplicate(new_name)

#     # Reset the width via CompoundStructure
#     compound_structure = new_wall_type.GetCompoundStructure()
#     layers = compound_structure.GetLayers()
    
#     new_wall_type.SetCompoundStructure(compound_structure)
#     # return "this is not completed."

def select_column_type(collector_of_column_types, key_type_name, selection_parameter=[], threshold_parameter=1e-3):
    
    # choose from the existing column_FamilySymbols in the project.
    seen = None
    for column_FamilySymbol in collector_of_column_types:
        
        column_type_name = column_FamilySymbol.Name.AsString() if hasattr(column_FamilySymbol, 'Name') else column_FamilySymbol.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if key_type_name in column_type_name:
            
            if selection_parameter:
                column_selection_parameter = column_FamilySymbol.LookupParameter("Width").AsDouble()
                # column_selection_parameter = convert_internal_units(column_selection_parameter, get_internal=False) # No need for unit change.     
            
                if abs(selection_parameter-column_selection_parameter) < threshold_parameter:
                    seen = column_FamilySymbol    
                    break
            
            else:
                seen = column_FamilySymbol
    
    if seen is None:
        raise ValueError("No suitable column type found in 'select_column_type'")
    else:
        return seen

def select_slab_type(collector_of_slab_types, key_type_name, selection_parameter=[], threshold_parameter=1e-3):
    
    # choose from the existing slab_ElementType in the project.
    seen = None
    for slab_type in collector_of_slab_types:
        
        slab_type_name = slab_type.Name.AsString() if hasattr(slab_type, 'Name') else slab_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()  
        if key_type_name in slab_type_name:
            
            if selection_parameter:
                slab_selection_parameter = slab_type.LookupParameter("Default Thickness").AsDouble()
                slab_selection_parameter = convert_internal_units(slab_selection_parameter, get_internal=False) # has need for unit change.
                
                if abs(selection_parameter-slab_selection_parameter) < threshold_parameter:
                    seen = slab_type    
                    break
            else:
                seen = slab_type
    
    if seen is None:
        raise ValueError("No suitable slab type found in 'select_slab_type'")
    else:
        return seen
    
def select_wall_type(collector_of_wall_types, key_type_name, selection_parameter=[], threshold_parameter=1e-3):
    
    # choose from the existing wall_ElementType in the project.
    seen = None
    for wall_type in collector_of_wall_types:
        
        wall_type_name = wall_type.Name.AsString() if hasattr(wall_type, 'Name') else wall_type.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()  
        if key_type_name in wall_type_name:
            
            if selection_parameter:
                wall_selection_parameter = wall_type.LookupParameter("Width").AsDouble()
                wall_selection_parameter = convert_internal_units(wall_selection_parameter, get_internal=False) # has need for unit change.
                
                if abs(selection_parameter-wall_selection_parameter) < threshold_parameter:
                    seen = wall_type    
                    break
            else:
                seen = wall_type
    
    if seen is None:
        raise ValueError("No suitable wall type found in 'select_wall_type'")
    else:
        return seen

def get_wall_location_curve(element_wall):
    
    wall_location = element_wall.Location
    
    if isinstance(wall_location, LocationCurve):
        wall_curve =  wall_location.Curve
        return wall_curve
    
    elif isinstance(wall_location, LocationPoint):
        # feasible.
        wall_point = wall_location.Point
        start_point = XYZ(
            convert_internal_units(wall_point.X - 5, get_internal=True), 
            convert_internal_units(wall_point.Y, get_internal=True), 
            convert_internal_units(wall_point.Z, get_internal=True))
        end_point = XYZ(
            convert_internal_units(wall_point.X + 5, get_internal=True), 
            convert_internal_units(wall_point.Y, get_internal=True), 
            convert_internal_units(wall_point.Z, get_internal=True))
        wall_curve = Line.CreateBound(start_point, end_point)
        
        return wall_curve
    
    else:
        raise ValueError("Uncovered cases for the location of the wall.")
