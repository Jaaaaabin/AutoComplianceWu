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
import Autodesk
from System.Collections.Generic import *
from System.Collections.Generic import List
from Autodesk.Revit.DB import ElementTransformUtils
from Autodesk.Revit.DB import ElementId, XYZ, Transaction, BuiltInCategory, LocationCurve

# =====================================================================================================
# IMPORT - REVIT Batch UTILITIES
import revit_script_util
from revit_script_util import Output

# =====================================================================================================
# IMPORT - CUSTOM FUNCTIONS.
from Tools.ComponentHandlerBase import NoWarningsFailurePreprocessor, ComponentHandlerBase

# =====================================================================================================
# CLASS - ComponentHandlerRamp (Subclass)
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
# ========= "RAMP" =========
# RAMP	CREATE	BuildingStorey	CREATE a RAMP in relation to the specified BuildingStorey
# RAMP	CREATE	Space	CREATE a RAMP in relation to the specified Space
# RAMP	CREATE	Element	CREATE a RAMP in relation to the specified Element (WALL)
# ------------------------------------------------------------------------------------------------------
# RAMP	MODIFY	BuildingStorey	MODIFY a RAMP in relation to the specified BuildingStorey
# RAMP	MODIFY	Space	MODIFY a RAMP in relation to the specified Space
# RAMP	MODIFY	Element	MODIFY a RAMP in relation to the specified Element (WALL)
# ------------------------------------------------------------------------------------------------------
# RAMP	SWAP	Element Family Type	SWAP a RAMP to another RAMP of a different Element Family Type
# RAMP	SWAP	Element Property	SWAP a RAMP to another RAMP with different Element Properties
# ------------------------------------------------------------------------------------------------------
# RAMP	DELETE	Element	DELETE a Element (RAMP)
# ------------------------------------------------------------------------------------------------------
class ComponentHandlerRamp(ComponentHandlerBase):
    """
    Handler class for ramp creation and revision logic.
    Ramps are copied/moved using ElementTransformUtils (no sub-components like stair runs/landings).
    main functions:
    - ramp_create:  duplicates a reference ramp to a new room location.
    - ramp_modify:  moves an existing ramp to a new room location.
    - ramp_delete:  deletes a ramp element.
    """

    def __init__(self, doc, enable_group_handling=True):

        self.doc = doc
        self._get_sorted_levels(doc)
        self.enable_group_handling = enable_group_handling

    # ==================== Group HELPER FUNCTIONS ====================
    def _get_group_id_or_invalid(self, el):
        """Return owning GroupId or InvalidElementId if none."""
        invalid = ElementId.InvalidElementId
        try:
            gid = el.GroupId
            return gid if gid and gid != invalid else invalid
        except:
            return invalid

    def _partition_targets_by_group(self, element_ids):
        """Partition elements into groups vs standalone."""
        invalid = ElementId.InvalidElementId
        group_int_ids = set()
        standalone_ids = List[ElementId]()

        for eid in element_ids:
            el = self.doc.GetElement(eid)
            if el is None:
                continue
            gid = self._get_group_id_or_invalid(el)
            if gid != invalid:
                group_int_ids.add(gid.IntegerValue)
            else:
                standalone_ids.Add(eid)

        group_ids = [ElementId(i) for i in group_int_ids]
        return group_ids, standalone_ids

    def _copy_elements_group_aware(self, element_ids_to_copy, move_vector):
        """Group-aware copying logic."""
        group_ids, standalone_ids = self._partition_targets_by_group(element_ids_to_copy)
        all_new_ids = List[ElementId]()

        for gid in group_ids:
            try:
                copied_group_ids = ElementTransformUtils.CopyElement(self.doc, gid, move_vector)
                for cid in copied_group_ids:
                    all_new_ids.Add(cid)
                Output("[INFO-HandlerRamp] Copied group: {} -> {}".format(gid.IntegerValue, copied_group_ids[0].IntegerValue))
            except Exception as ge:
                Output("[WARN-HandlerRamp] Failed to copy group {}: {}".format(gid.IntegerValue, str(ge)))

        if standalone_ids.Count > 0:
            try:
                copied_standalone_ids = ElementTransformUtils.CopyElements(self.doc, standalone_ids, move_vector)
                for cid in copied_standalone_ids:
                    all_new_ids.Add(cid)
                Output("[INFO-HandlerRamp] Copied {} standalone elements.".format(standalone_ids.Count))
            except Exception as ee:
                Output("[WARN-HandlerRamp] Failed to copy standalone elements: {}".format(str(ee)))

        return all_new_ids

    def _move_elements_group_aware(self, element_ids_to_move, move_vector):
        """Group-aware movement logic."""
        group_ids, standalone_ids = self._partition_targets_by_group(element_ids_to_move)

        if group_ids:
            Output("[INFO-HandlerRamp] Found {} group(s) containing ramp components.".format(len(group_ids)))
        if standalone_ids.Count > 0:
            Output("[INFO-HandlerRamp] Found {} standalone element(s) to move.".format(standalone_ids.Count))

        for gid in group_ids:
            ginst = self.doc.GetElement(gid)
            if ginst is None:
                continue
            try:
                if hasattr(ginst, "Pinned") and ginst.Pinned:
                    Output("[INFO-HandlerRamp] Group {} is pinned. Skipping.".format(gid.IntegerValue))
                    continue
                ElementTransformUtils.MoveElement(self.doc, gid, move_vector)
                Output("[INFO-HandlerRamp] Moved group: {}".format(gid.IntegerValue))
            except Exception as ge:
                Output("[WARN-HandlerRamp] Failed to move group {}: {}".format(gid.IntegerValue, str(ge)))

        if standalone_ids.Count > 0:
            try:
                ElementTransformUtils.MoveElements(self.doc, standalone_ids, move_vector)
                Output("[INFO-HandlerRamp] Moved {} standalone elements.".format(standalone_ids.Count))
            except Exception as ee:
                Output("[WARN-HandlerRamp] Failed to move standalone elements: {}".format(str(ee)))

    # ================================================================
    def _calculate_ramp_move_vector(
        self,
        ref_ramp,
        reference_org_room,
        reference_new_room,
        reference_new_wall,
        location_index=0,
        ):

        # use wall central point for move vector calculation, considering onoy the condition that one partial segment of the wall is located within the room.
        self.room_bdry_edge = 0.0
        room_pt_org = reference_org_room.Location.Point
        
        ramp_bbx = ref_ramp.get_BoundingBox(None)
        if ramp_bbx:
            pt_org = XYZ(
                (ramp_bbx.Min.X + ramp_bbx.Max.X) / 2,
                (ramp_bbx.Min.Y + ramp_bbx.Max.Y) / 2,
                room_pt_org.Z,
            )
        else:
            pt_org = room_pt_org
        
        # use room central point direct for move vector calculation.
        room_pt_new = reference_new_room.Location.Point
        wall_pt_new = self._get_room_relevant_wall_placement_point(
            room=reference_new_room, 
            wall=reference_new_wall, 
            location_index=location_index)
    
        pt_new = XYZ(
            (room_pt_new.X + wall_pt_new.X) * 0.5, 
            (room_pt_new.Y + wall_pt_new.Y) * 0.5, 
            room_pt_new.Z)

        move_vector = pt_new.Subtract(pt_org)

        return move_vector
    # ================================================================

    # ================================================
    # ================================================
    # ================================================
    # ================  C R E A T E  =================
    # ================================================
    # ================================================
    # ================================================
    def ramp_create(
        self,
        ref_ramp_id,
        ref_org_room_id,
        ref_room_id,
        ref_wall_id,
        params_ramp_create=0,
        use_group_handling=None,
        ):
        """
        # RAMP	CREATE	Space	        CREATE a RAMP in relation to the specified Space
        # RAMP	CREATE	Element	        CREATE a RAMP in relation to the specified Element (WALL)

        Duplicates a reference ramp to the target room by copying and translating.

        Parameters:
            ref_ramp_id (ElementId or int): ID of the reference ramp to copy.
            ref_org_room_id (ElementId or int): ID of the room containing the original ramp.
            ref_room_id (ElementId or int): ID of the target room where the new ramp will be placed.
            ref_org_wall_id (ElementId or int or None): Wall near original ramp (optional).
            ref_wall_id (ElementId or int or None): Target wall near new ramp location (optional).
            params_ramp_create (int): Location index for placement (0=center, 1=side1, 2=side2).
            use_group_handling (bool or None): Override instance-level enable_group_handling flag.
        """

        group_handling_active = (use_group_handling if use_group_handling is not None
                                 else self.enable_group_handling)

        if isinstance(ref_ramp_id, int):
            ref_ramp_id = ElementId(ref_ramp_id)
        if isinstance(ref_org_room_id, int):
            ref_org_room_id = ElementId(ref_org_room_id)
        if isinstance(ref_room_id, int):
            ref_room_id = ElementId(ref_room_id)
        if isinstance(ref_wall_id, int):
            ref_wall_id = ElementId(ref_wall_id)

        ref_ramp = self.doc.GetElement(ref_ramp_id)
        org_room = self.doc.GetElement(ref_org_room_id)
        new_room = self.doc.GetElement(ref_room_id)
        new_wall = self.doc.GetElement(ref_wall_id) if ref_wall_id else None

        if not ref_ramp or not org_room or not new_room:
            Output("[ERROR-HandlerRamp] Invalid input elements. Please check the provided IDs for ramp, original room, and new room.")
            return None

        t = None
        try:
            move_vector = self._calculate_ramp_move_vector(
                ref_ramp=ref_ramp,
                reference_org_room=org_room,
                reference_new_room=new_room,
                reference_new_wall=new_wall,
                location_index=params_ramp_create,
            )
            Output("[INFO-HandlerRamp] Move vector calculated.")

            element_ids_to_copy = List[ElementId]()
            element_ids_to_copy.Add(ref_ramp_id)

            t = Transaction(self.doc, "Duplicate Ramp from Room A to Room B")

            options = t.GetFailureHandlingOptions()
            options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
            t.SetFailureHandlingOptions(options)

            t.Start()

            # ==================== MODULAR COPY LOGIC ====================
            if group_handling_active:
                Output("[INFO-HandlerRamp] Using group-aware copying.")
                all_new_ids = self._copy_elements_group_aware(element_ids_to_copy, move_vector)
            else:
                Output("[INFO-HandlerRamp] Using simple copying.")
                all_new_ids = ElementTransformUtils.CopyElement(self.doc, ref_ramp_id, move_vector)
            # ============================================================

            t.Commit()

            if all_new_ids and all_new_ids.Count > 0:
                created_ramp = all_new_ids[0]
                Output("[INFO-HandlerRamp] Ramp duplicated successfully: {}".format(str(created_ramp.IntegerValue)))
                return created_ramp
            else:
                Output("[WARN-HandlerRamp] Ramp copy completed but no element identified.")
                return None

        except Exception as e:
            Output("[ERROR-HandlerRamp] Failed to duplicate ramp: {}".format(e))
            if t and t.HasStarted():
                t.RollBack()
            return None

    # ================================================
    # ================================================
    # ================================================
    # ================  M O D I F Y  =================
    # ================================================
    # ================================================
    # ================================================
    def ramp_modify(
        self,
        ref_ramp_id,
        ref_org_room_id,
        ref_room_id,
        ref_wall_id,
        params_ramp_modify=0,
        use_group_handling=None,
        ):
        """
        # RAMP	MODIFY	Space	        MODIFY a RAMP in relation to the specified Space
        # RAMP	MODIFY	Element	        MODIFY a RAMP in relation to the specified Element (WALL)

        Moves an existing ramp to the target room.

        Parameters:
            ref_ramp_id (ElementId or int): ID of the ramp to move.
            ref_org_room_id (ElementId or int): ID of the room containing the original ramp.
            ref_room_id (ElementId or int): ID of the target room where the ramp will be moved.
            ref_org_wall_id (ElementId or int or None): Wall near original ramp (optional).
            ref_wall_id (ElementId or int or None): Target wall near new ramp location (optional).
            params_ramp_modify (int): Location index for placement (0=center, 1=side1, 2=side2).
            use_group_handling (bool or None): Override instance-level enable_group_handling flag.
        """

        group_handling_active = (use_group_handling if use_group_handling is not None
                                 else self.enable_group_handling)

        if isinstance(ref_ramp_id, int):
            ref_ramp_id = ElementId(ref_ramp_id)
        if isinstance(ref_org_room_id, int):
            ref_org_room_id = ElementId(ref_org_room_id)
        if isinstance(ref_room_id, int):
            ref_room_id = ElementId(ref_room_id)
        if isinstance(ref_wall_id, int):
            ref_wall_id = ElementId(ref_wall_id)

        ref_ramp = self.doc.GetElement(ref_ramp_id)
        org_room = self.doc.GetElement(ref_org_room_id)
        new_room = self.doc.GetElement(ref_room_id)
        new_wall = self.doc.GetElement(ref_wall_id) if ref_wall_id else None

        if not ref_ramp or not org_room or not new_room:
            Output("[ERROR-HandlerRamp] Invalid input elements. Please check the provided IDs of ramp, original room, and new room.")
            return None

        t = None
        try:
            move_vector = self._calculate_ramp_move_vector(
                ref_ramp=ref_ramp,
                reference_org_room=org_room,
                reference_new_room=new_room,
                reference_new_wall=new_wall,
                location_index=params_ramp_modify,
            )
            Output("[INFO-HandlerRamp] Move vector calculated.")

            element_ids_to_move = List[ElementId]()
            element_ids_to_move.Add(ref_ramp_id)

            t = Transaction(self.doc, "Move Ramp to New Room")

            options = t.GetFailureHandlingOptions()
            options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
            t.SetFailureHandlingOptions(options)

            t.Start()

            # ==================== MODULAR MOVEMENT LOGIC ====================
            if group_handling_active:
                Output("[INFO-HandlerRamp] Using group-aware movement.")
                self._move_elements_group_aware(element_ids_to_move, move_vector)
            else:
                Output("[INFO-HandlerRamp] Using simple movement.")
                ElementTransformUtils.MoveElements(self.doc, element_ids_to_move, move_vector)
            # ================================================================

            t.Commit()

            Output("[INFO-HandlerRamp] Ramp moved successfully.")
            return ref_ramp_id

        except Exception as e:
            Output("[ERROR-HandlerRamp] Failed to move ramp: {}".format(e))
            if t and t.HasStarted():
                t.RollBack()
            return None

    # ================================================
    # ================================================
    # ================================================
    # ================  D E L E T E  =================
    # ================================================
    # ================================================
    # ================================================
    def ramp_delete(self, ref_ramp_id):
        """
        # RAMP	DELETE	Element	DELETE a Element (RAMP)
        """
        if isinstance(ref_ramp_id, int):
            ref_ramp_id = ElementId(ref_ramp_id)
        ramp = self.doc.GetElement(ref_ramp_id)

        if not ramp:
            Output("[ERROR-HandlerRamp] Ramp ID not valid.")
            return None

        t = Transaction(self.doc, "Delete Ramp")
        t.Start()
        try:
            self.doc.Delete(ramp.Id)
            t.Commit()
            Output("[INFO-HandlerRamp] Ramp deleted successfully.")
            return True
        except Exception as e:
            Output("[ERROR-HandlerRamp] Failed to delete ramp: {}".format(e))
            if t.HasStarted():
                t.RollBack()
            return None

    # ================================================
    # ================================================
    # ================================================
    # ================  S  W  A  P  ==================
    # ================================================
    # ================================================
    # ================================================
