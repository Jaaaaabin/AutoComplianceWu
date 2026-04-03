"""
Validation prompt caller for LLM-based issue extraction.

This module provides functionality to validate LLM models by processing
validation data and extracting issues using different prompters.
"""

import ast
import csv
import json
import os
import re
import shutil
import time
from typing import Dict, List, Any, Union

from tqdm import tqdm

from Interfaces.utils import get_project_root
from Interfaces.IssueExtractionPrompter import (
    IssueExtractionPrompterChatGPT,
    IssueExtractionPrompterDeepSeek
)

# Constants
DEFAULT_PROMPT_TYPE = "guid_not_in_description"

# LLM Model patterns
GPT_MODEL_PATTERNS = ["gpt", "mini", "o1", "o3", "o4"]
DEEPSEEK_MODEL = "deepseek-reasoner"

# =========================PREPARE DATA FUNCTIONS=========================

def prepare_solibri_data() -> None:
    """
    Load raw Solibri issue data and transform it into the standard validation format.
    Reads from val_prompt/ground_truth/solibri/samples_from_solibri_sf.json and
    writes to val_prompt/ground_truth/solibri/samples_from_solibri_merged.json.
    """
    path_val_solibri = os.path.join(get_project_root(), "val_prompt", "ground_truth", "solibri")
    path_val_solibri_raw_data = os.path.join(path_val_solibri, "samples_from_solibri_sf.json")
    
    path_val_data = os.path.join(get_project_root(), "val_prompt", "val_data")
    path_val_solibri_merged_data = os.path.join(path_val_solibri, "samples_from_solibri_merged.json")

    with open(path_val_solibri_raw_data, 'r', encoding='utf-8') as f:
        solibri_raw_data = json.load(f)
    print(f"Loaded {len(solibri_raw_data)} raw Solibri items from {path_val_solibri_raw_data}")

    transformed_data = []
    for subdict in solibri_raw_data:
        joined_description = subdict["uniqueKey"] + '\n' + subdict["description"] + '\n' + subdict.get("location", "")
        transformed_item = {
            "input": joined_description,
            "output": "",
            "final": {}
        }
        transformed_data.append(transformed_item)

    with open(path_val_solibri_merged_data, 'w', encoding='utf-8') as f:
        json.dump(transformed_data, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(transformed_data)} merged items to {path_val_solibri_merged_data}")


def convert_json_to_csv(json_file_path: str, csv_file_path: str) -> Dict[str, Any]:
    """
    Convert a processed validation result JSON file to CSV for manual comparison.
    Args:
        json_file_path: Path to the input JSON result file
        csv_file_path: Path for the output CSV file
    Returns:
        Dict with 'success', 'rows_processed', and 'message'/'error' fields
    """
    try:
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        headers = [
            'index',
            'input',
            'regulation_clause',
            'core_component_type',
            'core_component_type_number',
            'core_component_GUID',
            'checking_variable_name',
            'checking_variable_unit',
            'required_variable_value',
            'actual_variable_value',
            'bcf_id',
            'processing_time'
        ]

        with open(csv_file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=headers)
            writer.writeheader()

            for idx, item in enumerate(data, 1):
                row = {
                    'index': idx,
                    'input': item['input'],
                    'regulation_clause': item['final']['regulation_clause'],
                    'core_component_type': item['final']['core_component_type'],
                    'core_component_type_number': item['final']['core_component_type_number'],
                    'core_component_GUID': item['final']['core_component_GUID'],
                    'checking_variable_name': item['final']['checking_variable_name'],
                    'checking_variable_unit': item['final']['checking_variable_unit'],
                    'required_variable_value': item['final']['required_variable_value'],
                    'actual_variable_value': item['final']['actual_variable_value'],
                    'bcf_id': item['final']['bcf_id'],
                    'processing_time': item['time']
                }
                writer.writerow(row)

        return {
            'success': True,
            'rows_processed': len(data),
            'message': f'CSV file created successfully with {len(data)} rows'
        }

    except FileNotFoundError as e:
        return {'success': False, 'rows_processed': 0, 'error': f'File not found: {str(e)}'}
    except json.JSONDecodeError as e:
        return {'success': False, 'rows_processed': 0, 'error': f'Invalid JSON format: {str(e)}'}
    except KeyError as e:
        return {'success': False, 'rows_processed': 0, 'error': f'Missing expected key in JSON structure: {str(e)}'}
    except Exception as e:
        return {'success': False, 'rows_processed': 0, 'error': f'Unexpected error: {str(e)}'}


# =========================CALL PROMPTS=========================
def read_validation_data(
    val_filename: str) -> List[Dict[str, Any]]:
    """
    Read validation data from JSON file.
    Args:
        val_filename: Name of the validation data file
    Returns:
        List of validation data items
    Raises:
        FileNotFoundError: If the validation file doesn't exist
        json.JSONDecodeError: If the file contains invalid JSON
    """
    
    path_val_data = os.path.join(get_project_root(), "val_prompt", "val_data")
    samples_validation_json = os.path.join(path_val_data, val_filename)
    
    if not os.path.exists(samples_validation_json):
        raise FileNotFoundError(f"Validation file not found: {samples_validation_json}")
    
    try:
        with open(samples_validation_json, 'r', encoding='utf-8') as f:
            samples_validation_data = json.load(f)
        return samples_validation_data
    except json.JSONDecodeError as e:
        raise json.JSONDecodeError(f"Invalid JSON in validation file: {e}")


def save_validation_res(
    validation_filename: str, val_results: List[Dict[str, Any]], llm_model: str) -> None:
    """
    Save validation results to JSON file.
    Args:
        validation_filename: Original validation filename
        val_results: Validation results to save
        llm_model: LLM model used for prompting
    Raises:
        OSError: If unable to write to the output file
    """

    path_val_output = os.path.join(get_project_root(), "val_prompt", "val_res")
    clean_model_name = llm_model.replace("-", "_").replace(":", "_")
    validation_results_filename = validation_filename.replace(".json", f"_results_{clean_model_name}.json")
    output_path = os.path.join(path_val_output, validation_results_filename)
    
    # Ensure output directory exists
    os.makedirs(path_val_output, exist_ok=True)
    
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(val_results, f, indent=2, ensure_ascii=False)
        print(f"Saved validation results to {output_path}")
    except OSError as e:
        raise OSError(f"Failed to save validation results: {e}")


def select_llm_model(
    llm_model: str, prompt_text_type: str = DEFAULT_PROMPT_TYPE) -> Union[IssueExtractionPrompterChatGPT, IssueExtractionPrompterDeepSeek]:
    """
    Select appropriate LLM model prompter based on model type.
    Args:
        llm_model: Name of the LLM model
        prompt_text_type: Type of prompt text to use
    Returns:
        Appropriate prompter instance
    Raises:
        ValueError: If the LLM model is not supported
    Note:
        Adapted from Interfaces\pipeline\extract_check.py
    """

    # Check for GPT-based models
    if any(pattern in llm_model.lower() for pattern in GPT_MODEL_PATTERNS):
        print(f"Selected GPT-based model: {llm_model}")
        return IssueExtractionPrompterChatGPT(
            prompt_text_type=prompt_text_type, 
            model_type=llm_model
        )
    
    # Check for DeepSeek model
    elif llm_model == DEEPSEEK_MODEL:
        print(f"Selected DeepSeek model: {llm_model}")
        return IssueExtractionPrompterDeepSeek(
            prompt_text_type=prompt_text_type, 
            model_type=llm_model
        )
    
    else:
        raise ValueError(f"Unknown LLM model: {llm_model}")

def extract_issue_via_llm_model(
    issue_description: str, llm_model: str) -> str:
    """
    Extract issue using specified LLM model.
    Args:
        issue_description: Description of the issue to extract
        llm_model: LLM model to use for extraction
    Returns:
        Extracted issue response
        
    Note:
        Adapted from Interfaces\pipeline\extract_check.py
    """

    issue_extractor = select_llm_model(llm_model)
    response = issue_extractor.execute_prompter(issue_description)
    return response

def timed_llm_call(description: str, llm_model: str) -> Dict[str, Any]:
    """
    Call the LLM model and measure elapsed time.
    Args:
        description: Issue description to extract
        llm_model: LLM model to use
    Returns:
        Dict with 'output' (response or error string) and 'time' (seconds, rounded to 3dp)
    """
    start_time = time.time()
    try:
        output = extract_issue_via_llm_model(description, llm_model)
    except Exception as e:
        print(f"Error prompting item: {e}")
        output = f"Error: {str(e)}"
    elapsed = round(time.time() - start_time, 3)
    return {"output": output, "time": elapsed}


def prompt_validation_data(
    validation_data: List[Dict[str, Any]], llm_model: str) -> List[Dict[str, Any]]:
    """
    Prompt validation data using LLM model to generate responses.
    Args:
        validation_data: List of validation data items to prompt
        llm_model: LLM model to use for prompting
    Returns:
        Validation data with prompted outputs and timing information
    """

    prompted_data = []
    for issue_item in tqdm(validation_data, desc=f"Prompting [{llm_model}]", unit="item"):
        if "input" not in issue_item:
            print(f"Warning: Skipping item without 'input' field: {issue_item}")
            continue

        result = timed_llm_call(issue_item["input"], llm_model)
        issue_item_copy = issue_item.copy()
        issue_item_copy["output"] = result["output"]
        issue_item_copy["time"] = result["time"]
        prompted_data.append(issue_item_copy)

    return prompted_data


def process_prompt_data(prompted_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Process prompted data by disassembling prompt responses into structured issue parts.
    Args:
        prompted_data: List of prompted data items with outputs
    Returns:
        Processed data with disassembled issue parts
    """

    processed_data = []
    for item in prompted_data:
        item_copy = item.copy()
        
        if "output" in item and item["output"]:
            try:
                disassembled_parts = disassemble_prompt_response_to_issue_parts(item["output"])
                item_copy["final"] = disassembled_parts
            except Exception as e:
                print(f"Error processing prompt response: {e}")
                item_copy["final"] = {"error": str(e)}
        else:
            item_copy["final"] = {"error": "No output to process"}
        
        processed_data.append(item_copy)
    
    return processed_data


def disassemble_prompt_response_to_issue_parts(details_string: str) -> Dict[str, Any]:
    """
    Disassemble prompt response string into structured issue parts.
    Args:
        details_string: Raw prompt response string
    Returns:
        Dictionary containing structured issue parts following ComplianceIssue format
    """

    # Initialize info_issue structure with default values
    info_issue = {
        "regulation_clause": str(),
        "core_component_type": str(),
        "core_component_type_number": str(),
        "core_component_GUID": str(),
        "checking_variable_name": str(),
        "checking_variable_unit": str(),
        "required_variable_value": str(), 
        "actual_variable_value": str(),
        "bcf_id": str(),  # BCF issue ID
        "other_component_GUID": list(),  # we use this to store the ifcguids from the viewpoint file.
    }
    
    # Clean the string by removing code block markers
    details_dic_cleaned = re.sub(r"```(?:python)?\n|\n```", "", details_string).strip()
    
    try:
        # Parse string into dictionary
        details_dict = ast.literal_eval(details_dic_cleaned)
        
        # Update info_issue with parsed values
        for key in info_issue.keys():
            if key in details_dict:
                info_issue[key] = details_dict[key]
        
        return info_issue
        
    except (SyntaxError, ValueError) as e:
        print(f"Error parsing string: {e}")
        return {"error": f"Failed to parse response: {str(e)}"}


def main(validation_filename: str, llm_model: str) -> None:
    """
    Main function to run validation process.
    Configuration can be modified here for different runs.
    """
    
    try:
        # Load validation data
        print(f"Loading data from: {validation_filename}")
        validation_data = read_validation_data(validation_filename)
        print(f"Loaded {len(validation_data)} validation items")
        
        # Prompt data
        print(f"Prompting with model: {llm_model}")
        prompted_data = prompt_validation_data(validation_data, llm_model)
        
        # Process data
        print(f"Processing data: {validation_filename}, {llm_model}")
        processed_prompted_data = process_prompt_data(prompted_data)
        
        # Save results
        save_validation_res(validation_filename, processed_prompted_data, llm_model)
        print("Validation process completed successfully")
        
    except Exception as e:
        print(f"Error in validation process: {e}")
        raise

if __name__ == "__main__":

    main(
        validation_filename="samples_from_ibc_in_paper.json", 
        llm_model="gpt-4o-mini")

