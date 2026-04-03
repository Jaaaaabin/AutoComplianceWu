# prompts.py
import os
import json
from dotenv import load_dotenv

# -------------------------------------------------------------------------------------------------------------
# ----------------------------------------------Constants------------------------------------------------------
NUM_STRATEGY = 1

# Building Component Categories
BUILDING_COMPONENT_CATEGORIES = """
- WALL
- DOOR
- WINDOW
- STAIR
- SLAB
- ROOF
- RAMP
"""

# Change Operations
CHANGE_OPERATIONS = """
- CREATE: Add a building component of a specified category.
- MODIFY: Adjust the geometry (e.g., position, orientation) of an existing component.
- SWAP: Change the family type of an existing component to alter its semantic or classification properties.
- DELETE: Remove an existing building component.
"""

# Spatial Building Hierarchy - SF: Changed to ElementFamilyType and ElementProperty to be consistent
SPATIAL_BUILDING_HIERARCHY = """
- BuildingStorey: floor-level scope for design changes that influence multiple spaces or elements within a storey.
- Space: room-level scope for modifications that affect enclosed functional areas.
- Element: component-level scope for adjustments that influence individual building elements.
- ElementFamilyType: type-level scope for revisions that affect the family or classification.
- ElementProperty:  parameter-level scope for updates that influence individual attributes of an element.
"""

# Output Format Template - SF: I would remove the comments if not necessarily needed --- Why do we work with objects and not just a list?
# SF: -  Fixed 'BUILDING COMPONENT CATEGORY' --- does it need to be fixed?
    # "proposal_2": {
    #     .... 
    # }
OUTPUT_FORMAT_TEMPLATE = """
{
    "proposal_1": {
        "component_category": "...",
        "change_operation": "...",
        "spatial_hierarchy": "...",
        "rationale": "...",         # Short explanation of why this change and scope are proposed   
    }
}
"""
# ----------------------------------------------------------------------------------------------------------------------------------
# ----------------------------------------------Advanced Transformation Prompt------------------------------------------------------
load_dotenv(dotenv_path="operators.env", override=True) # operator constants.

def get_env_list(var, default=None):
    val = os.getenv(var)
    if val is None:
        return default if default is not None else []
    try:
        # Try to parse as JSON list
        return json.loads(val)
    except Exception:
        # Fallback: split by comma
        return [v.strip() for v in val.split(",") if v.strip()]
    
VALID_OPERATORS_COMBINATIONS = get_env_list("VALID_OPERATORS_COMBINATIONS", default=[])

# ## CRITICAL CONSTRAINT
# You MUST ONLY use combinations from the provided VALID COMBINATIONS list.
# Each proposal must exactly match one of the valid combinations below.
# DO NOT create new combinations or modify existing ones.
# ## VALID COMBINATIONS - USE ONLY THESE
# The following combinations are the **ONLY valid options**.
# You must select exactly 3 different combinations from this list for your 3 proposals:
# {valid_operators_combinations}
# ## VALIDATION CHECK
# Before submitting your response, verify that:
# Each proposal's component_category matches the input category
# Each proposal's change_operation is one of: CREATE, MODIFY, SWAP, DELETE
# Each proposal's spatial_hierarchy is one of: BuildingStorey, Space, Element, ElementFamilyType, ElementProperty
# Each proposal combination exists in the valid combinations list above
# Each must exactly match one of the valid combinations from the list above.
# SF: I would really try to remove the VALID_OPERATIONS_COMBINATIONS - especially by having the descriptions together with the combinations, the LLM basically does nothing...
# If really needed, I'd rather have a post processing step to filter for the allowed (i.e., implememted) combinations
PROMPT_TRANSFORMATION_BASE = """
## INSTRUCTIONS
You are acting as a design assistant integrated into a building modeling and compliance authoring tool. 
Given a high-level design improvement strategy, your task is to propose {num_strategy} specific and well-formatted solutions 
that apply **different types of component changes** across various **spatial scopes** within the building hierarchy.

## CONTEXT
Use only the following predefined vocabularies (do **not** invent new values):

**BUILDING COMPONENT CATEGORY**:
{building_component_categories}

**CHANGE OPERATION**:
{change_operations}

**SPATIAL BUILDING HIERARCHY**:
{spatial_building_hierarchy}

## SELECTION RULES
1. **component_category**: Must match the given input category exactly.  
2. **change_operation**: Choose one from *CREATE*, *MODIFY*, *SWAP*, or *DELETE*.
3. **spatial_hierarchy**: Choose one from *BuildingStorey*, *Space*, *Element*, *ElementFamilyType*, or *ElementProperty*.
4. **Diversity**: Vary *change_operation* and *spatial_hierarchy* across the {num_strategy} proposals whenever possible, avoid duplicates.
5. **Validity**: Use only values from the vocabularies above (no synonyms, no new categories)

## OUTPUT FORMAT
Return a **Python dictionary** that matches **exactly** this structure (no extra keys, no prose):
{output_format_template}

""".format(
    num_strategy=NUM_STRATEGY,
    building_component_categories=BUILDING_COMPONENT_CATEGORIES, 
    change_operations=CHANGE_OPERATIONS, 
    spatial_building_hierarchy=SPATIAL_BUILDING_HIERARCHY,
    output_format_template=OUTPUT_FORMAT_TEMPLATE)

# ----------------------------------------------------------------------------------------------------------------------------------
# ----------------------------------------------Basic Extraction Prompt------------------------------------------------------------
# Extraction Output Format - SF: Rather than just specifying the format, I would rather make it a one-shot prompt - that shows the extracted information based on one of the unused IBC rules
EXTRACTION_OUTPUT_FORMAT = """
{
    "regulation_clause": "IBC SECTION 1012 RAMPS 1012_2",
    "core_component_type": "Ramp",
    "core_component_type_number": "",
    "core_component_GUID": "",
    "checking_variable_name": "slope",
    "checking_variable_unit": "%",
    "required_variable_value": "8.00",
    "actual_variable_value": "10.00"
}
"""

# SF: What do you mean by "[...]"? - Should we give the inch and feet symbols?  - Rounding the value to 2 decimal places? Not sure how helpful X-Y Z/F is for the LLM.  I think working with examples is better.
PROMPT_EXTRACTION_BASE="""
## INSTRUCTIONS
- You are an expert in OOP and building regulations.
- Keep all labels and names exactly as provided.
- Remove redundant text while ensuring clarity.

## Component & Numbers
- If the related building regulation clause is not explicitly specified, use "None" for the clause.
- Extract the issue-related component GUID if an IFC compressed GUID (22-character base64-like string matching `[0-9A-Za-z_\-$]`) is present; otherwise set it to "None".
- Core component numbers are typically stored within brackets ([...]) in the text; if no identifier is found, set it to "None".
- The component name associated with that identifier should be classified as the core component type.
When the issue involves multiple components, this typically refers to the enclosing space.

## Variable values & Units
- Convert any dimension expressed in feet–inch notation of the form X-Y Z/F (e.g., 20-9 7/8) into decimal feet, rounded to two decimal places (e.g., 20.82).
- Remove the unit from all numeric values and store it separately under the corresponding unit key.
- When possible, parse numeric variable values and round them to two decimal places.
- Always use feet (ft) for length, square feet (sq ft) for area, and percentage (%) for slope.

## OUTPUT FORMAT
Convert the structured information into a Python dictionary aligned to the following keys and example:
{extraction_output_format}
""".format(extraction_output_format=EXTRACTION_OUTPUT_FORMAT)

# SF: Can't you just tell it to extract the GUID or None if not available?, added.
PROMPT_GUID_NOT_IN_DESCRIPTION  = PROMPT_EXTRACTION_BASE
PROMPT_GUID_IS_IN_DESCRIPTION   = PROMPT_EXTRACTION_BASE
# ---------------------------------------------------------------------