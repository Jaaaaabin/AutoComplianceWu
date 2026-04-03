import os
import json
from Interfaces.utils import get_project_root, print_step
from dotenv import load_dotenv
from config import BASE_PATH, INI_BASE_PATH, REL_PATH_CHECKLIST_IBC, REAL_PATH_TEXT_SOLUTION
from config import LLMConfig

project_config = LLMConfig()

from Interfaces.DependencyGraphConstructor import DependencyGraphConstructor

def get_graph_paths(suffix_override=None):
    """
    STEP 1: PATH MANAGEMENT AND DATA ORGANIZATION
    
    Generates standardized paths for graph data storage and retrieval.
    Supports versioning through suffix_override for different design iterations.
    
    This function establishes the directory structure where:
    - BIM component data (vertices) will be stored
    - Relationship data (edges) will be stored  
    - Graph serialization files will be saved
    - Visualization states will be maintained

    Parameters:
        suffix_override (str or int): If provided, replaces the last folder (e.g., "0000", "0001", ...).

    Returns:
        dict: {
            "design_data_dir",
            "graph_data_path",
            "graph_v_path",
            "graph_e_path"
        }
    """
    base_path = BASE_PATH
    ini_base_path = INI_BASE_PATH
    if not base_path:
        raise EnvironmentError("BASE_PATH is not set or is empty.")
    if not ini_base_path:
        raise EnvironmentError("INI_BASE_PATH is not set or is empty.")

    if suffix_override is not None:
        # Always use the provided suffix_override as the last folder (e.g., '0000', '0001', ...)
        suffix_override = str(suffix_override)
        current_path = ini_base_path[:-1] + [suffix_override]
    else:
        # Default to the initial round, which should be '0000'
        current_path = ini_base_path

    project_root = get_project_root()
    design_data_dir = os.path.join(project_root, *current_path)

    return {
        "design_data_dir": design_data_dir,
        "graph_data_path": os.path.join(design_data_dir, "dependency_graph_data.gpickle"),
        "graph_v_path": os.path.join(design_data_dir, "dependency_graph_data_v.json"),
        "graph_e_path": os.path.join(design_data_dir, "dependency_graph_data_e.json"),
    }

def start_graph(
    dict_graph_directory,
    set_display=True,
    convert_html_to_pdf=True):
    """
    STEP 2: GRAPH CONSTRUCTION FROM BIM DATA
    
    Constructs a dependency graph from extracted BIM component data and relationships.
    This step transforms the raw BIM data (from AInitialRun.py) into a structured
    graph representation that can be analyzed and enriched with additional data.
    
    Key operations:
    - Loads component instances (walls, doors, rooms, etc.) as graph nodes
    - Loads relationship data (spatial, structural, accessibility) as graph edges
    - Serializes the graph to JSON format for interoperability
    - Optionally sets up visualization parameters
    
    Parameters:
        dict_graph_directory: Dictionary containing all necessary file paths
        set_display: Whether to initialize visualization components
    """
    design_data_dir = dict_graph_directory['design_data_dir']
    graph_data_path = dict_graph_directory['graph_data_path']
    graph_v_path = dict_graph_directory['graph_v_path']
    graph_e_path = dict_graph_directory['graph_e_path']

    # Initialize graph constructor with BIM data directory
    graph_builder = DependencyGraphConstructor(
        data_directory=design_data_dir, graph_data_path=graph_data_path)
    
    # -------- Exclusion for simplicity -------- 
    # 'accessible_connectivity',
    # 'adjacent_connectivity',
    # 'locational_alignment',
    # 'spatial_containment',
    # 'structural_support',

    graph_builder.configure_edge_filters(
        exclude_types=['locational_alignment'],
        exclude_subtypes={
            'adjacent_connectivity':{'slab-wall', 'slab-space', 'slab-wall'},
            'structural_support':{'column-column', 'wall-column', 'slab-column','slab-wall'}
            }) 
    
    # Build the dependency graph from component and relationship data
    graph_builder.build(mode='create')
    
    # Export graph structure to JSON for external processing and debugging
    graph_builder.export_v_e_to_json(v_path=graph_v_path, e_path=graph_e_path)

    # Optional visualization setup (can be disabled for headless operation)
    if set_display:
        graph_builder.setup_visualization(
            user_config = {
                "projection_elev": 30,
                "projection_azim": 30})
        graph_builder.save_visualization_state(vis_state_index="base")
        graph_builder.create_visualization(convert_html_to_pdf=convert_html_to_pdf)

    return graph_builder

def update_graph_with_issues(
    graph_builder,
    index_rounds=0,
    llm_model=None,
    set_display=True,
    ibc_rules_file_path=None,
    ruleset_group_label=None):
    """
    STEP 3: ISSUE INTEGRATION FROM CHECK RESULTS
    
    Integrates issue data from code compliance checks (Solibri/BCF) into the dependency graph.
    This step enriches the graph nodes with issue information, linking specific problems
    to building components and establishing traceability between design elements and violations.
    
    Key operations:
    - Loads IBC rule definitions for issue categorization
    - Reads issue data from check results (BCF format)
    - Maps issues to specific graph nodes (building components)
    - Updates node attributes with issue severity, rule references, and descriptions
    - Optionally creates issue-highlighted visualizations
    
    Parameters:
        graph_builder: DependencyGraphConstructor instance with built graph
        index_rounds: Round identifier for versioning, "0000" for initial setup
        llm_model: Model identifier for file naming conventions
        set_display: Whether to create issue-highlighted visualizations
        issues_file_path: Optional override for issues file path
        ibc_rules_file_path: Optional override for IBC rules file path
    """
    index_rounds_foldername = f"{index_rounds:04d}"

    if llm_model is None:
        llm_model = project_config.OPENAI_MODEL
    issues_file_path = os.path.join(
        get_project_root(), "data_from_checks", "res", "issues",str(index_rounds_foldername), f"issues_final_{llm_model}.json")
    
    # Read the checklist of ibc rules for issue categorization
    if ibc_rules_file_path is None:
        ibc_rule_checklist_path_rela = REL_PATH_CHECKLIST_IBC
        ibc_checklist_dir = os.path.join(get_project_root(), *ibc_rule_checklist_path_rela)
    else:
        ibc_checklist_dir = ibc_rules_file_path
    
    with open(ibc_checklist_dir, 'r') as f:
        numbers_ibc_rules = json.load(f)

    # Read the issues from check results (BCF format) + update the issue information on graph nodes
    graph_builder.reset_node_attribute_issues()  # Clear previous issue data
    graph_builder.store_issues_on_graph(issues_file_path, numbers_ibc_rules)  # Map issues to nodes
    graph_builder.highlight_issues_on_graph()  # Update node attributes for visualization

    # Optional visualization with issue highlighting
    if set_display:
        graph_builder.save_visualization_state(vis_state_index=index_rounds)
        graph_builder.create_visualization(
            vis_label=index_rounds,
            ruleset_group_label=ruleset_group_label)

    return graph_builder

def update_graph_with_suggestions(
    graph_builder,
    index_rounds=0,
    llm_model=None,
    suggestions_file_path=None):
    """
    STEP 4: SUGGESTION INTEGRATION FOR DESIGN IMPROVEMENTS
    
    Integrates design improvement suggestions (from LLM analysis) into the dependency graph.
    This step adds resolution strategies and improvement recommendations to graph nodes,
    creating a comprehensive view of both problems and potential solutions.
    
    Key operations:
    - Reads suggestion data from LLM analysis results
    - Maps suggestions to specific graph nodes (building components)
    - Updates node attributes with improvement strategies and priority levels
    - Enables traceability between issues and their proposed resolutions
    
    Parameters:
        graph_builder: DependencyGraphConstructor instance with built graph
        index_rounds: Round identifier for versioning, "0000" for initial setup
        llm_model: Model identifier for file naming conventions
        suggestions_file_path: Optional override for suggestions file path
    """

    # TODO: for dynamic suggestions we can use a similar logic here.
    index_rounds_foldername = f"{index_rounds:04d}"

    if llm_model is None:
        llm_model = project_config.OPENAI_MODEL
    if suggestions_file_path is None:
        suggestion_file_path_rela = REAL_PATH_TEXT_SOLUTION
        file_of_suggestions = os.path.join(get_project_root(), *suggestion_file_path_rela, f"resolution_{llm_model}.json")
    else:
        file_of_suggestions = suggestions_file_path
    
    # Update the suggestions on graph nodes
    graph_builder.reset_node_attribute_suggestions()  # Clear previous suggestion data
    graph_builder.store_suggestions_on_graph(file_of_suggestions)  # Map suggestions to nodes

    return graph_builder

def main(
    suffix_override=None,
    set_display=True,
    convert_html_to_pdf=True,
    include_issues=True,
    include_suggestions=True,
    index_rounds=0,
    ibc_rules_file_path=None,
    suggestions_file_path=None,
    ruleset_group_label=None):
    """
    MAIN PIPELINE: COMPLETE GRAPH TRANSLATION AND ENRICHMENT
    
    Orchestrates the complete translate_graph pipeline, transforming BIM data into
    an enriched dependency graph with integrated issue and suggestion data.
    
    This function serves as the primary entry point for graph processing and can be
    easily integrated into larger design analysis workflows.
    
    Pipeline Steps:
    1. Path management and data organization - Sets up directory structure and file paths
    2. Graph construction from BIM data - Builds dependency graph from component relationships  
    3. Issue integration (optional) - Enriches graph with code compliance issues
    4. Suggestion integration (optional) - Adds design improvement recommendations
    
    Parameters:
        suffix_override: Optional suffix for versioning (e.g., "0000", "0001", "0002")
        set_display: Whether to create visualizations (disable for headless operation)
        include_issues: Whether to integrate issue data from check results
        include_suggestions: Whether to integrate suggestion data from LLM analysis
        index_rounds: Round identifier for versioning (typically "0000" for initial setup)
        llm_model: Model identifier for file naming conventions
        issues_file_path: Optional override for issues file path
        ibc_rules_file_path: Optional override for IBC rules file path
        suggestions_file_path: Optional override for suggestions file path
    
    Returns:
        graph_builder: DependencyGraphConstructor instance with all data integrated
    """
    print_step()
    
    # Step 1: Path management and data organization
    dict_graph_directory = get_graph_paths(suffix_override)
    
    # Step 2: Graph construction from BIM data
    graph_builder = start_graph(
        dict_graph_directory,
        set_display=set_display,
        convert_html_to_pdf=convert_html_to_pdf)

    # Step 3: Issue integration (optional)
    if include_issues:
        graph_builder = update_graph_with_issues(
            graph_builder,
            index_rounds=index_rounds,
            ibc_rules_file_path=ibc_rules_file_path,
            ruleset_group_label=ruleset_group_label
        )
    
    # Step 4: Suggestion integration (optional)
    if include_suggestions:
        graph_builder = update_graph_with_suggestions(
            graph_builder,
            index_rounds=index_rounds,
            suggestions_file_path=suggestions_file_path
        )

    graph_builder.save_graph_gpickle()

    return graph_builder

if __name__ == "__main__":

    main()