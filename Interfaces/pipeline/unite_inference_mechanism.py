import os
import json
import copy
from itertools import product
from Interfaces.utils import get_project_root, print_step
from Interfaces.InferenceEngine import InferenceEngine

def get_design_data_paths():

    project_root = get_project_root()

    path_dir_design = os.path.join(project_root, 'data_from_checks', 'operations')
    filename_operators = 'operators.json'
    filename_operations = 'operations.json'

    return path_dir_design, filename_operators, filename_operations

def operator_preparation_engine(
    graph_builder,
    path_dir_design,
    filename_operators,
    filename_operations,
    write_inter_json=True):
    
    # ----------------------- Initialize the engine.
    engine = InferenceEngine(
        graph_builder,
        output_dir=path_dir_design,
        filename_operators=filename_operators,
        filename_operations=filename_operations)
    
    engine.formulate_revision_operators()
    
    # ----------------------- Preparation steps.
    # 1. Building up operators. -> operators.json
    engine.operator_formalization()

    # 2. Cleaning operators. -> operators_1_clean.json
    engine.operators_cleaning(export_json=write_inter_json)

    # 3. Linking operators. -> operators_issue_management.json
    engine.operators_issue_management(export_json=write_inter_json)

    # 4. Aligning dependency for operators. -> operators_2_alignment.json
    engine.operators_graph_alignment(export_json=write_inter_json)

    # 5. General context for operators. -> operators_3_context.json
    engine.operators_contextualization(export_json=write_inter_json)

    return engine

def concretize_operators_as_operations(engine, sampling_mode, batch_size):

    engine.operators_to_operations_inter_fuzzy()
    engine.operators_to_operations_inter_specific()
    engine.operators_enumeration_preparation()
    engine.revision_operation_initialization(sampling_mode=sampling_mode, batch_size=batch_size)
    return engine

def main(graph_builder, sampling_mode, batch_size):

    print_step()
    
    # ------------------------------------------------
    # Define paths.
    path_dir_design, filename_operators, filename_operations = get_design_data_paths()

    # ------------------------------------------------
    # Prepare the operators
    engine = operator_preparation_engine(
        graph_builder=graph_builder, 
        path_dir_design=path_dir_design, 
        filename_operators=filename_operators, 
        filename_operations=filename_operations)

    # ------------------------------------------------
    # Generate the operations.
    engine = concretize_operators_as_operations(
        engine=engine, 
        sampling_mode=sampling_mode, 
        batch_size=batch_size)

    return engine