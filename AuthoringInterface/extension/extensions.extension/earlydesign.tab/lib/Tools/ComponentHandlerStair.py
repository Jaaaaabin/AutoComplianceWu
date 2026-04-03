#! python3
# # IMPORT - BASIC PACKAGES 
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
#

import clr
import traceback

import revit_script_util
from revit_script_util import Output

clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')
import Autodesk
from System.Collections.Generic import *
from System.Collections.Generic import List
from Autodesk.Revit.DB import ElementTransformUtils, IFailuresPreprocessor
from Autodesk.Revit.DB import ElementId, XYZ, Line, Transaction, StairsEditScope, LocationCurve

from Autodesk.Revit.DB.Architecture import StairsRun, StairsLanding, StairsRunJustification 
from RevitServices.Transactions import TransactionManager

# =====================================================================================================
# IMPORT - REVIT Batch UTILITIES
import revit_script_util
from revit_script_util import Output

# =====================================================================================================
# IMPORT - CUSTOM FUNCTIONS. 
from Tools.ComponentHandlerBase import NoWarningsFailurePreprocessor, ComponentHandlerBase
from Tools.GeneralSettings import convert_python_to_curve_list
from Tools.ComponentHandlerSlab import ComponentHandlerSlab

# =====================================================================================================
# CLASS - ComponentHandlerStair (Subclass)
# =====================================================================================================
# =====================================================================================================
# =====================================================================================================
# ========= "STAIR" =========
# STAIR	CREATE	BuildingStorey	CREATE a STAIR in relation to the specified BuildingStorey
# STAIR	CREATE	Space	CREATE a STAIR in relation to the specified Space
# STAIR	CREATE	Element	CREATE a STAIR in relation to the specified Element (WALL)
# ------------------------------------------------------------------------------------------------------
# STAIR	MODIFY	BuildingStorey	MODIFY a STAIR in relation to the specified BuildingStorey
# STAIR	MODIFY	Space	MODIFY a STAIR in relation to the specified Space
# STAIR	MODIFY	Element	MODIFY a STAIR in relation to the specified Element (WALL)
# ------------------------------------------------------------------------------------------------------
# STAIR	SWAP	Element Family Type	SWAP a STAIR to another STAIR of a different Element Family Type
# STAIR	SWAP	Element Property	SWAP a STAIR to another STAIR with different Element Properties
# ------------------------------------------------------------------------------------------------------
# STAIR	DELETE	Element	DELETE a Element (STAIR)
# ------------------------------------------------------------------------------------------------------
class ComponentHandlerStair(ComponentHandlerBase):
    """
    Definition of the Class
    Handler class for stair related functions.
    """

    def __init__(self, doc, enable_group_handling=True):

        # Some links as Core References:
        # https://help.autodesk.com/view/RVT/2015/ENU/?guid=GUID-C60041FB-069E-4C89-BE67-A0593E790995
        # https://forum.dynamobim.com/t/stairs-disappearing-via-python/32952
        # https://forum.dynamobim.com/t/create-stairs-from-cad-link-list-of-lines-with-python-script/53999/9
        
        self.doc = doc
        self._get_sorted_levels(doc)
        self.enable_group_handling = enable_group_handling  # NEW: Control flag
    
    def _get_wall_center(self, wall):
        location = wall.Location
        if isinstance(location, LocationCurve):
            curve = location.Curve
            return curve.Evaluate(0.5, True)  # mid-point
        else:
            raise Exception("Wall does not have a LocationCurve.")
    
    # ================================================================
    def _calculate_stair_move_vector(
        self,
        ref_stair,
        reference_org_room,
        reference_new_room,
        reference_new_wall,
        location_index=1,
        ):
        
        # use wall central point for move vector calculation, considering onoy the condition that one partial segment of the wall is located within the room.
        self.room_bdry_edge = 0.0
        room_pt_org = reference_org_room.Location.Point
        
        stair_bbx = ref_stair.get_BoundingBox(None)
        if stair_bbx:
            pt_org = XYZ(
                (stair_bbx.Min.X + stair_bbx.Max.X) / 2,
                (stair_bbx.Min.Y + stair_bbx.Max.Y) / 2,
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

    # def _calculate_stair_move_vector_alternative(
    #     self,
    #     reference_org_room,
    #     reference_new_room,
    #     reference_org_wall=None,
    #     reference_new_wall=None,
    #     location_index=1,
    #     ref_stair=None,
    #     ):
    #     """
    #     Alternative move-vector strategy.

    #     pt_org is always the org room center (no org-wall projection).

    #     Candidate pt_new positions (wall-snapped preferred over room center):
    #       1. new_room_pt_new  = reference_new_room.Location.Point
    #       2. new_wall_pt_new  = _get_room_relevant_wall_placement_point(...)  [if wall given]

    #     The preferred candidate is fitted via _fit_point_inside_room (ref_stair always used
    #     when provided) before computing the final move_vector.
    #     """
    #     pt_org = reference_org_room.Location.Point

    #     # Candidate 1: new room center
    #     new_room_pt_new = reference_new_room.Location.Point

    #     # Candidate 2: wall-snapped point (only if wall is given)
    #     new_wall_pt_new = None
    #     if reference_new_wall is not None:
    #         try:
    #             new_wall_pt_new = self._get_room_relevant_wall_placement_point(
    #                 room=reference_new_room,
    #                 wall=reference_new_wall,
    #                 location_index=location_index,
    #             )
    #         except Exception as e:
    #             Output("[WARN-HandlerStair] Wall point retrieval failed: {}".format(e))

    #     # Prefer wall-snapped candidate; fall back to room center
    #     if new_wall_pt_new is not None:
    #         pt_new = self._fit_point_inside_room(new_wall_pt_new, pt_org, reference_new_room, ref_stair)
    #         Output("[INFO-HandlerStair] Wall-snapped placement fitted and used.")
    #     else:
    #         pt_new = self._fit_point_inside_room(new_room_pt_new, pt_org, reference_new_room, ref_stair)
    #         Output("[INFO-HandlerStair] Room-center placement fitted and used.")

    #     move_vector = pt_new.Subtract(pt_org)
    #     return move_vector

    # def _fit_point_inside_room(self, pt_new, pt_org, room, ref_stair):
    #     """
    #     Ensures that after applying the move vector (pt_new - pt_org) the stair fits inside room.

    #     If ref_stair is provided:
    #         Step 1 - Check intended pt_new (wall-projection or room-center based).
    #         Step 2 - If fails, compute pt_new_centered: places the stair's bounding box center
    #                  at the room center. This is the most likely position to fit.
    #         Step 3 - If still fails, bisect between pt_new_centered and pt_new (8 iters).
    #                  A stair larger than the room will never pass.
    #     If ref_stair is None:
    #         Simple IsPointInRoom check on pt_new, then bisect towards room center.

    #     Returns the (possibly adjusted) pt_new.
    #     """
    #     room_center = room.Location.Point
    #     z = room_center.Z

    #     if ref_stair is not None:
    #         # Compute union bounding box: stair + all runs + all landings.
    #         # The main stair element BoundingBox alone does NOT cover sub-components.
    #         all_elements = [ref_stair]
    #         try:
    #             for eid in ref_stair.GetStairsRuns():
    #                 el = self.doc.GetElement(eid)
    #                 if el: all_elements.append(el)
    #         except: pass
    #         try:
    #             for eid in ref_stair.GetStairsLandings():
    #                 el = self.doc.GetElement(eid)
    #                 if el: all_elements.append(el)
    #         except: pass

    #         min_x = min_y = float('inf')
    #         max_x = max_y = float('-inf')
    #         for el in all_elements:
    #             bbx = el.get_BoundingBox(None)
    #             if bbx is None: continue
    #             min_x = min(min_x, bbx.Min.X); min_y = min(min_y, bbx.Min.Y)
    #             max_x = max(max_x, bbx.Max.X); max_y = max(max_y, bbx.Max.Y)

    #         stair_center_x = (min_x + max_x) * 0.5
    #         stair_center_y = (min_y + max_y) * 0.5
    #         print("[DEBUG] Stair center_x and center_y: ({:.2f}, {:.2f})".format(stair_center_x, stair_center_y))

    #         def _passes(pt):
    #             dx = pt.X - pt_org.X
    #             dy = pt.Y - pt_org.Y
    #             corners = [
    #                 XYZ(min_x + dx, min_y + dy, z),
    #                 XYZ(max_x + dx, min_y + dy, z),
    #                 XYZ(min_x + dx, max_y + dy, z),
    #                 XYZ(max_x + dx, max_y + dy, z),
    #             ]
    #             return all(room.IsPointInRoom(c) for c in corners)

    #         # Step 1: intended placement
    #         if _passes(pt_new):
    #             Output("[INFO-HandlerStair] Stair footprint fits at intended placement.")
    #             return pt_new

    #         Output("[WARN-HandlerStair] Stair footprint outside room at intended placement. Trying room-center placement.")

    #         # Step 2: place stair bbox center at room_center.
    #         # pt_new_centered sets pt_org at room_center + (pt_org - stair_center),
    #         # so that stair_center + displacement = room_center.
    #         pt_new_centered = XYZ(
    #             room_center.X + (pt_org.X - stair_center_x),
    #             room_center.Y + (pt_org.Y - stair_center_y),
    #             room_center.Z,
    #         )
    #         if _passes(pt_new_centered):
    #             Output("[INFO-HandlerStair] Stair footprint fits with room-center placement.")
    #             return pt_new_centered

    #         Output("[WARN-HandlerStair] Room-center placement also fails. Bisecting between intended and centered.")

    #         # Step 3: bisect between pt_new and pt_new_centered
    #         pt_a = pt_new
    #         pt_b = pt_new_centered
    #         for _ in range(8):
    #             pt_mid = XYZ((pt_a.X + pt_b.X) * 0.5, (pt_a.Y + pt_b.Y) * 0.5, room_center.Z)
    #             if _passes(pt_mid):
    #                 Output("[INFO-HandlerStair] Stair footprint fits after bisection.")
    #                 return pt_mid
    #             pt_a = pt_mid  # narrow towards centered side

    #         Output("[WARN-HandlerStair] Stair footprint could not fit inside room. Stair may be larger than room. Using room-center placement.")
    #         return pt_new_centered

    #     else:
    #         # No stair reference: check pt_new itself, bisect towards room center if needed.
    #         if room.IsPointInRoom(XYZ(pt_new.X, pt_new.Y, z)):
    #             return pt_new
    #         Output("[WARN-HandlerStair] pt_new outside room. Bisecting towards room center.")
    #         for _ in range(8):
    #             pt_new = XYZ(
    #                 (pt_new.X + room_center.X) * 0.5,
    #                 (pt_new.Y + room_center.Y) * 0.5,
    #                 room_center.Z,
    #             )
    #             if room.IsPointInRoom(XYZ(pt_new.X, pt_new.Y, z)):
    #                 Output("[INFO-HandlerStair] pt_new bisected inside room.")
    #                 return pt_new
    #         Output("[WARN-HandlerStair] pt_new could not be moved inside room. Using last midpoint.")
    #         return pt_new

    # ==================== Group HELPER FUNCTIONS====================
    def _partition_targets_by_group(self, element_ids):
        """
        Partition elements into groups vs standalone.
        """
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

    def _create_elements_group_aware(self, element_ids_to_copy, move_vector):
        """
        Group-aware copying logic.
        """
        group_ids, standalone_ids = self._partition_targets_by_group(element_ids_to_copy)
        all_new_ids = List[ElementId]()

        # Phase 1: Copy groups
        for gid in group_ids:
            try:
                copied_group_ids = ElementTransformUtils.CopyElement(self.doc, gid, move_vector)
                for cid in copied_group_ids:
                    all_new_ids.Add(cid)
                Output("[INFO-HandlerStair] Copied group: {} -> {}".format(gid.IntegerValue, copied_group_ids[0].IntegerValue))
            except Exception as ge:
                Output("[WARN-HandlerStair] Failed to copy group {}: {}".format(gid.IntegerValue, str(ge)))

        # Phase 2: Copy standalone elements
        if standalone_ids.Count > 0:
            try:
                copied_standalone_ids = ElementTransformUtils.CopyElements(self.doc, standalone_ids, move_vector)
                for cid in copied_standalone_ids:
                    all_new_ids.Add(cid)
                Output("[INFO-HandlerStair] Copied {} standalone elements.".format(standalone_ids.Count))
            except Exception as ee:
                Output("[WARN-HandlerStair] Failed to copy standalone elements: {}".format(str(ee)))
                
        return all_new_ids
    
    def _modify_elements_group_aware(self, element_ids_to_move, move_vector):
        """Group-aware movement logic."""
        group_ids, standalone_ids = self._partition_targets_by_group(element_ids_to_move)
        
        if group_ids:
            Output("[INFO-HandlerStair] Found {} group(s) containing stair components.".format(len(group_ids)))
        if standalone_ids.Count > 0:
            Output("[INFO-HandlerStair] Found {} standalone element(s) to move.".format(standalone_ids.Count))

        # Phase 1: Move groups
        for gid in group_ids:
            ginst = self.doc.GetElement(gid)
            if ginst is None:
                continue
            try:
                if hasattr(ginst, "Pinned") and ginst.Pinned:
                    Output("[INFO-HandlerStair] Group {} is pinned. Skipping.".format(gid.IntegerValue))
                    continue
                ElementTransformUtils.MoveElement(self.doc, gid, move_vector)
                Output("[INFO-HandlerStair] Moved group: {}".format(gid.IntegerValue))
            except Exception as ge:
                Output("[WARN-HandlerStair] Failed to move group {}: {}".format(gid.IntegerValue, str(ge)))

        # Phase 2: Move standalone elements
        if standalone_ids.Count > 0:
            try:
                ElementTransformUtils.MoveElements(self.doc, standalone_ids, move_vector)
                Output("[INFO-HandlerStair] Moved {} standalone elements.".format(standalone_ids.Count))
            except Exception as ee:
                Output("[WARN-HandlerStair] Failed to move standalone elements: {}".format(str(ee)))

    def _get_group_id_or_invalid(self, el):
        """Return owning GroupId or InvalidElementId if none."""
        invalid = ElementId.InvalidElementId
        try:
            gid = el.GroupId  # many elements expose this
            return gid if gid and gid != invalid else invalid
        except:
            return invalid

    # ===============================================
    def stair_create(
        self,
        ref_stair_id,
        ref_org_room_id,
        ref_room_id,
        ref_wall_id,
        params_stair_create=1,
        use_group_handling=None):

        """[docstring remains the same]"""

        group_handling_active = (use_group_handling if use_group_handling is not None 
                                else self.enable_group_handling)
        
        # Compulsory input part
        if isinstance(ref_stair_id, int):
            ref_stair_id = ElementId(ref_stair_id)
        if isinstance(ref_org_room_id, int):
            ref_org_room_id = ElementId(ref_org_room_id)
        if isinstance(ref_room_id, int):
            ref_room_id = ElementId(ref_room_id)
        if isinstance(ref_wall_id, int):
            ref_wall_id = ElementId(ref_wall_id)

        ref_stair = self.doc.GetElement(ref_stair_id)
        org_room = self.doc.GetElement(ref_org_room_id)
        new_room = self.doc.GetElement(ref_room_id)
        new_wall = self.doc.GetElement(ref_wall_id) if ref_wall_id else None

        # Safety check
        if not ref_stair or not org_room or not new_room:
            Output("[ERROR-HandlerStair] Invalid input elements. Please check the provided IDs for stair, original room, and new room.")
            return None

        # Creation by copying
        t = None
        try:
            move_vector = self._calculate_stair_move_vector( 
                ref_stair=ref_stair,
                reference_org_room=org_room, 
                reference_new_room=new_room,
                reference_new_wall=new_wall,
                location_index=params_stair_create)
            Output("[INFO-HandlerStair] Move vector calculated")

            # ==================== COLLECT STAIR COMPONENTS ====================
            element_ids_to_copy = List[ElementId]()
            
            # Add main stair ID
            if ref_stair_id:
                element_ids_to_copy.Add(ref_stair_id)

            # FIX: Add defensive checks for subcomponents
            try:
                run_ids = ref_stair.GetStairsRuns()
                if run_ids and run_ids.Count > 0:
                    for eid in run_ids:
                        if eid and eid.IntegerValue != -1:
                            element_ids_to_copy.Add(eid)
            except Exception as e:
                Output("[WARN-HandlerStair] Could not get stair runs: {}".format(e))

            try:
                landing_ids = ref_stair.GetStairsLandings()
                if landing_ids and landing_ids.Count > 0:
                    for eid in landing_ids:
                        if eid and eid.IntegerValue != -1:
                            element_ids_to_copy.Add(eid)
            except Exception as e:
                Output("[WARN-HandlerStair] Could not get stair landings: {}".format(e))

            try:
                support_ids = ref_stair.GetStairsSupports()
                if support_ids and support_ids.Count > 0:
                    for eid in support_ids:
                        if eid and eid.IntegerValue != -1:
                            element_ids_to_copy.Add(eid)
            except Exception as e:
                Output("[WARN-HandlerStair] Could not get stair supports: {}".format(e))
            # ====================================================================

            t = Transaction(self.doc, "Duplicate Stair from Room A to Room B")

            # Failure processor
            options = t.GetFailureHandlingOptions()
            options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
            t.SetFailureHandlingOptions(options)

            t.Start()
            
            # ==================== MODULAR COPY LOGIC ====================
            if group_handling_active:
                Output("[INFO-HandlerStair] Using group-aware copying.")
                all_new_ids = self._create_elements_group_aware(element_ids_to_copy, move_vector)
            else:
                Output("[INFO-HandlerStair] Using simple copying.")
                all_new_ids = ElementTransformUtils.CopyElement(self.doc, ref_stair.Id, move_vector)
            # ============================================================
            
            t.Commit()

            # FIX: Better validation of copied elements
            created_stair = None
            
            if all_new_ids and all_new_ids.Count > 0:
                # Find the main stair among the copied elements
                for new_id in all_new_ids:
                    try:
                        new_element = self.doc.GetElement(new_id)
                        if new_element and hasattr(new_element, 'GetStairsRuns'):
                            created_stair = new_id
                            break
                    except Exception as e:
                        Output("[WARN-HandlerStair] Error checking element {}: {}".format(new_id, e))
                        continue
                
                # Fallback: use first copied element
                if not created_stair:
                    try:
                        created_stair = all_new_ids[0]
                    except Exception as e:
                        Output("[ERROR-HandlerStair] Cannot access first element: {}".format(e))
            
            if created_stair:
                Output("[INFO-HandlerStair] Stair duplicated successfully: {}".format(str(created_stair.IntegerValue)))
            else:
                Output("[WARN-HandlerStair] Stair copy operation completed but no stair element identified.")
                return None
            
            # Create opening in slab
            if created_stair:
                try:
                    slab_handler = ComponentHandlerSlab(self.doc)
                    slab_handler.slab_modify(created_stair, ref_room_id)
                    Output("[INFO-HandlerStair] Slab modification has been executed after 'stair_create'.")
                except Exception as e:
                    Output("[WARN-HandlerStair] Slab modification failed: {}".format(e))

            return created_stair
        
        except Exception as e:
            Output("[ERROR-HandlerStair] Failed to duplicate stair: {}".format(e))
            import traceback
            Output("[ERROR-HandlerStair] Traceback: {}".format(traceback.format_exc()))
            if t and t.HasStarted():
                t.RollBack()
            return None
    
    def _create_stair_by_levels_curves(self, bottom_top_level_ids, stair_curves):
    
        stair_curve_brdy, stair_curve_rise, stair_curve_path = stair_curves
        stair_curve_brdy = convert_python_to_curve_list(stair_curve_brdy)
        stair_curve_rise = convert_python_to_curve_list(stair_curve_rise)
        stair_curve_path = convert_python_to_curve_list(stair_curve_path)
        
        # -------------------------------------
        # Step 1: Force-close all transactions (safe-guard)
        print("[DEBUG] Forcing close of all active transactions...")
        TransactionManager.Instance.ForceCloseTransaction()
        
        # -------------------------------------
        # Step 2: Check if doc is modifiable
        if self.doc.IsModifiable:
            print("[ERROR] Document is currently modifiable. Cannot start StairsEditScope.")
            return

        # -------------------------------------
        # Step 3: start stairs scope
        # NOTE for 'StairsEditScope': 
        # StairsEditScope is not permitted to start at this moment for one of the following possible reasons:
        # The document is in read-only state, or the document is currently modifiable, 
        # or there already is another edit mode active in the document.
        try:
            print("[DEBUG] Starting StairsEditScope...")
            stair_scope = StairsEditScope(self.doc, "Sketched Stair")
            stair_id = stair_scope.Start(bottom_top_level_ids[0], bottom_top_level_ids[1])
            stair_based_elevation = self.doc.GetElement(bottom_top_level_ids[0]).Elevation
            
        except Exception as e:
            print("[ERROR] Failed to start StairsEditScope:", e)
            return

        # -------------------------------------
        # Step 4: Normal transaction to place stair run
        __title__ = "Create Sketched Stair"
        t = Transaction(self.doc, __title__)
        t.Start()
        
        try:
            # Create the run
            run = StairsRun.CreateSketchedRun(
                self.doc,
                stair_id,
                stair_based_elevation,
                stair_curve_brdy,
                stair_curve_rise,
                stair_curve_path
            )
            t.Commit()

            # --- Commit the stair edit scope ---
            try:
                stair_scope.Commit(NoWarningsFailurePreprocessor())
            except Exception as e:
                print("[WARNING] Commit error:")
                for line in traceback.format_exc().splitlines():
                    print(line)

        except Exception as e:
            print("[ERROR] During stair creation:", e)
            for line in traceback.format_exc().splitlines():
                print(line)
            t.RollBack()
            run = None
        
        finally:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            print("[INFO] Stair creation process finished.")
            return run

    # ===============================================
    def stair_modify(
        self,
        ref_stair_id,
        ref_org_room_id,
        ref_room_id,
        ref_wall_id,
        params_stair_modify=1, 
        use_group_handling=None):
        """
        # STAIR	MODIFY	BuildingStorey	        MODIFY a STAIR in relation to the specified BuildingStorey
        # STAIR	MODIFY	Space	                MODIFY a STAIR in relation to the specified Space
        # STAIR	MODIFY	Element	                MODIFY a STAIR in relation to the specified Element (WALL)
        """
        # Determine if group handling should be used
        group_handling_active = (use_group_handling if use_group_handling is not None 
                               else self.enable_group_handling)

        # compulsory input part
        if isinstance(ref_stair_id, int):
            ref_stair_id = ElementId(ref_stair_id)
        if isinstance(ref_org_room_id, int):
            ref_org_room_id = ElementId(ref_org_room_id)
        if isinstance(ref_room_id, int):
            ref_room_id = ElementId(ref_room_id)
        if isinstance(ref_wall_id, int):
            ref_wall_id = ElementId(ref_wall_id)

        ref_stair = self.doc.GetElement(ref_stair_id)
        org_room = self.doc.GetElement(ref_org_room_id)
        new_room = self.doc.GetElement(ref_room_id)
        new_wall = self.doc.GetElement(ref_wall_id) if ref_wall_id else None

        # Safety check
        if not ref_stair or not org_room or not new_room:
            Output("[ERROR-HandlerStair] Invalid input elements. Please check the provided IDs of stair, original room, and new room.")
            return None

        # Creation by moving.
        try:
            t = Transaction(self.doc, "Move Stair to New Room")

            move_vector = self._calculate_stair_move_vector( 
                ref_stair=ref_stair,
                reference_org_room=org_room, 
                reference_new_room=new_room,
                reference_new_wall=new_wall,
                location_index=params_stair_modify)
            Output("[INFO-HandlerStair] Move vector calculated.")

            # Collect all subcomponents of the stair (run, landing, supports)
            element_ids_to_move = List[ElementId]()  # Start with empty .NET list
            run_ids = ref_stair.GetStairsRuns()
            landing_ids = ref_stair.GetStairsLandings()
            support_ids = ref_stair.GetStairsSupports()

            # Add main stair ID
            if ref_stair_id:
                element_ids_to_move.Add(ref_stair_id)

            # Add subcomponent IDs safely
            for eid in run_ids:
                if eid:
                    element_ids_to_move.Add(eid)
            for eid in landing_ids:
                if eid:
                    element_ids_to_move.Add(eid)
            for eid in support_ids:
                if eid:
                    element_ids_to_move.Add(eid)
            
            # Setup failure processor
            options = t.GetFailureHandlingOptions()
            options.SetFailuresPreprocessor(NoWarningsFailurePreprocessor())
            t.SetFailureHandlingOptions(options)

            t.Start()
            # ==================== MODULAR MOVEMENT LOGIC ====================
            if group_handling_active:
                Output("[INFO-HandlerStair] Using group-aware movement.")
                self._modify_elements_group_aware(element_ids_to_move, move_vector)
            else:
                Output("[INFO-HandlerStair] Using simple movement.")
                ElementTransformUtils.MoveElements(self.doc, element_ids_to_move, move_vector)
            # ================================================================
            t.Commit()

            modified_stair = ref_stair_id
            Output("[INFO-HandlerStair] Stair modified successfully.".format(str(modified_stair.IntegerValue)))
            
            # ---------------------- create opening in slab below(lower) / above(upper) stair ----------------------
            slab_handler = ComponentHandlerSlab(self.doc)
            slab_handler.slab_modify(modified_stair, ref_room_id)
            Output("[INFO-HandlerStair] Slab modification has been executed after 'stair_modify'.")

            Output("[INFO-HandlerStair] Stair moved successfully to new room.")
            return ref_stair

        except Exception as e:
            
            Output("[ERROR-HandlerStair] Failed to move stair: {}".format(e))
            if t.HasStarted():
                t.RollBack()
            return None
    # NEW 
    # ===============================================

    # ================================================
    # ================================================
    # ================================================
    # ================  D E L E T E  =================
    # ================================================
    # ================================================
    # ================================================
    def stair_delete(self, ref_stair_id):
        """
       # STAIR	DELETE	Element	DELETE a Element (STAIR)
        """
        if isinstance(ref_stair_id, int):
            ref_stair_id = ElementId(ref_stair_id)
        stair = self.doc.GetElement(ref_stair_id)
        if not stair:
            Output("[ERROR-HandlerStair] Stair ID not valid.")
            return None

        t = Transaction(self.doc, "Delete Stair")
        t.Start()
        try:
            self.doc.Delete(stair.Id)
            t.Commit()
            Output("[INFO-HandlerStair] Stair deleted successfully.")
            return True
        except Exception as e:
            Output("[ERROR-HandlerStair] Failed to delete stair: {}".format(e))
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