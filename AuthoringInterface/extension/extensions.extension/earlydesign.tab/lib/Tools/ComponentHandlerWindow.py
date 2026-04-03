#! python3
# # IMPORT - BASIC PACKAGES
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
#
import clr

import revit_script_util
from revit_script_util import Output

clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')
from System.Collections.Generic import *
from Autodesk.Revit.DB import FilteredElementCollector
from Autodesk.Revit.DB import Transaction, BuiltInCategory, ElementId, BuiltInParameter
from Autodesk.Revit.DB import Structure, FamilyInstance, LocationPoint

# IMPORT - CUSTOM FUNCTIONS.
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
#
from Tools.ComponentHandlerBase import NoWarningsFailurePreprocessor, ComponentHandlerBase

# FUNCTIONS
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
#

# CLASS - ComponentHandlerWindow (Subclass)
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
# ========= "WINDOW" =========
# WINDOW	CREATE	Space	CREATE a WINDOW in relation to the specified Space
# WINDOW	CREATE	Element	CREATE a WINDOW in relation to the specified Element (WALL)
# ----> window_create(self, ref_room_id, ref_wall_id, ref_window_id, params_window_create)
# ------------------------------------------------------------------------------------------------------
# WINDOW	MODIFY	Element	MODIFY a WINDOW in relation to the specified Element (WALL)
# ----> window_modify(self, ref_room_id, ref_wall_id, ref_window_id, params_window_modify)
# ------------------------------------------------------------------------------------------------------
# WINDOW	SWAP	Element Family Type	SWAP a WINDOW to another WINDOW of a different Element Family Type
# WINDOW	SWAP	Element Property	SWAP a WINDOW to another WINDOW with different Element Properties
# ------------------------------------------------------------------------------------------------------
# WINDOW	DELETE	Element	DELETE a Element (WINDOW)
# ----> window_delete(self, ref_window_id)
# ------------------------------------------------------------------------------------------------------
class ComponentHandlerWindow(ComponentHandlerBase):
    """
    Handler class for window creation and revision logic.
    main functions:
    - window_create:    creates a window on a wall within the room's projection scope.
    - window_modify:    moves a window along the wall within the room's projection scope.
    - window_delete:    deletes a window element.
    """
    def __init__(self, doc):

        self.doc = doc
        self._get_sorted_levels(doc)

        self.default_reference_component_id = self._get_default_reference_component_id(doc, BuiltInCategory.OST_Windows)

    # ================================================
    # ================================================
    # ================================================
    # ================  C R E A T E  =================
    # ================================================
    # ================================================
    # ================================================
    def window_create(
        self,
        ref_room_id,
        ref_wall_id,
        ref_window_id=None,
        params_window_create=0,  # 0=center, 1=side1, 2=side2
        ):
        """
        # WINDOW	CREATE	Space	        CREATE a WINDOW in relation to the specified Space
        # WINDOW	CREATE	Element	        CREATE a WINDOW in relation to the specified Element (WALL)

        ref_window_id:
            count the number of windows in the project, and use the one that is most frequently used via '_count_element_types_by_category'
        ref_room_id:
            if given, use the given room;
            if not given, use one of the rooms that are connected to the wall.
        ref_wall_id:
            if given, use the given wall;
            if not given, use one of the walls that are bounded around the room.
        """

        # get the default component as reference for creation.
        ref_window_id = self.default_reference_component_id if ref_window_id is None else ref_window_id
        ref_window = self.doc.GetElement(ref_window_id)
        if not ref_window:
            Output("[ERROR-HandlerWindow] Invalid reference window ID.")
            return None
        ref_window_type = self.doc.GetElement(ref_window.GetTypeId())

        room = self.doc.GetElement(ref_room_id)
        wall = self.doc.GetElement(ref_wall_id)

        room_bdry_edge_in_feet = 1.00
        return self._create_window_on_wall_within_room(
            room=room,
            wall=wall,
            window_type=ref_window_type,
            location_index=params_window_create,
            room_bdry_edge_in_feet=room_bdry_edge_in_feet,)

    def _create_window_on_wall_within_room(
        self,
        room,
        wall,
        room_bdry_edge_in_feet,  # in feet
        location_index=0,
        window_type=None,
        level=None):
        """
        Places a window at a point along a wall within the room's projection scope.
        location_index = 0 means the center of the wall;
        location_index = 1 means one side of the wall (side of the room);
        location_index = 2 means another side of the wall (side of the room);
        """

        self.room_bdry_edge = room_bdry_edge_in_feet * 3.28084
        level = self.doc.GetElement(wall.LevelId)

        if not window_type:
            raise ValueError("[ERROR] No window type provided.")
            # window_type = FilteredElementCollector(self.doc)\
            #     .OfCategory(BuiltInCategory.OST_Windows)\
            #     .WhereElementIsElementType()\
            #     .FirstElement()

        placement_point = self._get_room_relevant_wall_placement_point(
            room, wall, location_index=location_index)

        if not window_type.IsActive:
            t = Transaction(self.doc, "Activate Window Type")
            t.Start()
            window_type.Activate()
            t.Commit()

        t = Transaction(self.doc, "Insert the Window")

        options = t.GetFailureHandlingOptions()
        options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
        t.SetFailureHandlingOptions(options)
    
        sill_height_ft = 0.8000 * 3.28084  # 0.8 m converted to feet (Revit internal units)

        t.Start()
        try:
            window = self.doc.Create.NewFamilyInstance(placement_point, window_type, wall, level, Structure.StructuralType.NonStructural)
            sill_param = window.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
            if sill_param and not sill_param.IsReadOnly:
                sill_param.Set(sill_height_ft)
            t.Commit()
            Output("[INFO-HandlerWindow] Window created successfully.")
            return window
        except Exception as e:
            Output("[ERROR-HandlerWindow] Failed to place window.")
            t.RollBack()

    # ================================================
    # ================================================
    # ================================================
    # ================  M O D I F Y  =================
    # ================================================
    # ================================================
    # ================================================
    def window_modify(
        self,
        ref_room_id,
        ref_wall_id,
        ref_window_id,
        params_window_modify=0,  # 0=center, 1=side1, 2=side2
        ):
        """
        # WINDOW	MODIFY	Space	        MODIFY a WINDOW in relation to the specified Space
        # WINDOW	MODIFY	Element	        MODIFY a WINDOW in relation to the specified Element (WALL)
        """

        window = self.doc.GetElement(ref_window_id)
        room = self.doc.GetElement(ref_room_id)
        wall = self.doc.GetElement(ref_wall_id)

        room_bdry_edge_in_feet = 1.00
        res_modification = self._modify_window_along_wall_within_room(
            window=window,
            wall=wall,
            room=room,
            location_index=params_window_modify,
            room_bdry_edge_in_feet=room_bdry_edge_in_feet,
        )

        if res_modification == 'create':
            Output("[INFO-HandlerWindow] Window needs to be created on the target wall.")
            Output("[INFO-HandlerWindow] Creating new window and deleting the old one.")
            self.window_create(
                ref_room_id=ref_room_id,
                ref_wall_id=ref_wall_id,
                ref_window_id=ref_window_id,
                params_window_create=params_window_modify,
                )
            self.window_delete(ref_window_id)
            return
        else:
            return

    def _modify_window_along_wall_within_room(
        self,
        window,
        wall,
        room,
        room_bdry_edge_in_feet,  # in feet
        location_index=1,  # 0=center, 1=side1, 2=side2
        ):
        """
        Moves a window along the host wall, constrained within the room's projection scope.
        Parameters:
            window (FamilyInstance): The window to move.
            wall (Wall): The wall to move along.
            room (Room): Room that defines the target scope.
            location_index = 0 means the center of the wall;
            location_index = 1 means one side of the wall (side of the room);
            location_index = 2 means another side of the wall (side of the room);
        """

        self.room_bdry_edge = room_bdry_edge_in_feet * 3.28084

        if not isinstance(window, FamilyInstance):
            Output("[ERROR-HandlerWindow] Provided element is not a FamilyInstance.")
            return
        if not wall or not hasattr(wall.Location, "Curve"):
            Output("[ERROR-HandlerWindow] Wall does not have valid geometry.")
            return

        placement_point = self._get_room_relevant_wall_placement_point(
            room,
            wall,
            location_index=location_index)

        if not placement_point:
            Output("[ERROR-HandlerWindow] Placement point could not be computed.")
            return

        window_loc = window.Location
        if not isinstance(window_loc, LocationPoint):
            Output("[ERROR-HandlerWindow] Window location is not a point location.")
            return

        # Re-host window if needed (compare current host with target wall)
        current_host = window.Host
        if current_host.Id != wall.Id:
            Output("[INFO-HandlerWindow] Window needs to be re-hosted from wall {} to wall {}".format(
                current_host.Id, wall.Id))
            return 'create'
        else:
            Output("[INFO] Window already hosted on target wall.")

        move_vec = placement_point.Subtract(window_loc.Point)

        t = Transaction(self.doc, "Move Window Within Room Scope")

        options = t.GetFailureHandlingOptions()
        options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
        t.SetFailureHandlingOptions(options)

        t.Start()
        try:
            window_loc.Move(move_vec)
            t.Commit()
            Output("[INFO-HandlerWindow] Window moved.")
        except Exception as e:
            Output("[ERROR-HandlerWindow] Failed to move window.")
            t.RollBack()

    # ================================================
    # ================================================
    # ================================================
    # ================  D E L E T E  =================
    # ================================================
    # ================================================
    # ================================================
    def window_delete(self, ref_window_id):
        """
        # WINDOW	DELETE	Element	DELETE a Element (WINDOW)
        """
        if isinstance(ref_window_id, int):
            ref_window_id = ElementId(ref_window_id)
        ref_window = self.doc.GetElement(ref_window_id)

        if not ref_window:
            Output("[ERROR-HandlerWindow] Window element not found.")
            return False

        try:
            t = Transaction(self.doc, "Delete Window")
            t.Start()
            self.doc.Delete(ref_window.Id)
            t.Commit()
            Output("[INFO-HandlerWindow] Window deleted.")
            return True
        except Exception as e:
            Output("[ERROR-HandlerWindow] Failed to delete window.")
            if t.HasStarted():
                t.RollBack()
            return False

    # ================================================
    # ================================================
    # ================================================
    # ================  S  W  A  P  ==================
    # ================================================
    # ================================================
    # ================================================
