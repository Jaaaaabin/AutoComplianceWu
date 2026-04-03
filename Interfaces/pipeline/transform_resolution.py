import os
import re
import json
import ast
from collections import defaultdict
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

from Interfaces.utils import get_project_root, print_step
from Interfaces.IssueExtractionPrompter import IssueExtractionPrompterChatGPT, IssueExtractionPrompterDeepSeek

from config import LLMConfig
project_config = LLMConfig()

def load_paths():
    """
    Load file paths from environment variables.
    """
    load_dotenv()
    project_root = get_project_root()
    try:
        rule_path_rela = ast.literal_eval(os.getenv("REAL_PATH_TEXT_RULE", "[]"))
        solution_path_rela = ast.literal_eval(os.getenv("REAL_PATH_TEXT_SOLUTION", "[]"))
    except (SyntaxError, ValueError) as e:
        raise ValueError("Invalid path format in environment variables.") from e
    return os.path.join(project_root, *rule_path_rela), os.path.join(project_root, *solution_path_rela)

def load_regulation_text(rule_file_path):
    """
    Load regulation texts from a JSON file at the given path.
    """
    if not os.path.exists(rule_file_path):
        raise FileNotFoundError(f"Regulation file not found at: {rule_file_path}")
    
    with open(rule_file_path, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Regulation JSON must be a dictionary of id -> text.")
            return data
        except json.JSONDecodeError as e:
            raise ValueError("Invalid JSON format in regulation file.") from e

def parse_named_proposal_dict(response, required_keys=None, debug=False):
    """
    Parse response where proposals are returned as a dictionary of named entries.

    Returns a list of proposal dicts (values only).
    Raises a ValueError if structure is invalid.

    Parameters:
        response (str): the raw LLM output
        required_keys (list): list of required keys per proposal
        debug (bool): if True, prints cleaned input and parsing steps
    """
    if required_keys is None:
        required_keys = ["component_category", "change_operation", "spatial_hierarchy"]

    try:
        # Step 1: Unescape special characters
        if isinstance(response, str):
            response = bytes(response, "utf-8").decode("unicode_escape")

        # Step 2: Remove markdown-style code fences
        response_cleaned = re.sub(r"^```[^\n]*\n|\n```$", "", response.strip())

        if debug:
            print("CLEANED RESPONSE:\n", response_cleaned)

        # Step 3: Try parsing JSON first
        try:
            data = json.loads(response_cleaned)
        except json.JSONDecodeError:
            data = ast.literal_eval(response_cleaned)  # fallback

        if not isinstance(data, dict):
            raise ValueError("Top-level structure is not a dictionary.")

        # Step 4: Validate structure and contents
        proposals = []
        for key, value in data.items():
            if not isinstance(value, dict):
                raise ValueError(f"{key} is not a dictionary.")
            missing = [k for k in required_keys if k not in value]
            if missing:
                raise ValueError(f"{key} is missing required keys: {missing}")
            proposals.append(value)

        return proposals

    except Exception as e:
        raise ValueError(f"Failed to parse named proposal dictionary: {e}")

def propose_solutions_with_prompt(
    regulation_data,
    output_file,
    llm_models,
    ):
    """
    Extract existing issues from JSON (extract-prompt-mode)
    or create new issues (call-prompt-mode) using OpenAI llm_models.
    """

    def get_issue_extractor(
        llm_model, prompt_text_type):
        
        # decide which prompter to use based on the llm_model: to be updated or optimized later.
        if "gpt" in llm_model or "mini" in llm_model or "o1" in llm_model or "o3" in llm_model or "o4" in llm_model:
            return IssueExtractionPrompterChatGPT(
                prompt_text_type=prompt_text_type, model_type=llm_model)

        elif llm_model == "deepseek-reasoner":
            return IssueExtractionPrompterDeepSeek(
                prompt_text_type=prompt_text_type, model_type=llm_model)

        else:
            raise ValueError("Unknown llm model: {}".format(llm_model))

    def extract_resolution_with_prompter(
        rule_id,
        regulation_resolution_description,
        llm_model,
        prompt_text_type="ppt_transformation_base",
        ):
        
        issue_extractor = get_issue_extractor(llm_model, prompt_text_type)

        regulation_description = regulation_resolution_description['regulation']
        resolution_description = regulation_resolution_description['conceptual_resolutions']

        all_proposals = []
        for resolution_proposal in resolution_description:

            response = issue_extractor.execute_prompter(resolution_proposal)
            structured_response = parse_named_proposal_dict(
                response, required_keys=["component_category", "change_operation", "spatial_hierarchy"]) # skip the rationale part.
                # response, required_keys=["component_category", "change_operation", "spatial_hierarchy", "rationale"]) 
            all_proposals+=structured_response
            
        return rule_id, {
            'regulation': regulation_description,
            prompt_text_type: all_proposals,
        }
    
    output_all = {}
    for llm_model in llm_models:
        print(f"\033[1m\033[94m [Transformation Prompt - {llm_model}] \033[0m : started ...")

        llm_model_results = {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {
                executor.submit(extract_resolution_with_prompter, rule_id, desc, llm_model): rule_id
                for rule_id, desc in regulation_data.items()
            }
            for future in tqdm(as_completed(futures), total=len(futures),
                               desc=f"Analyzing with {llm_model}", colour="blue"):
                rule_id, result = future.result()
                llm_model_results[rule_id] = result

        print(f"\033[1m\033[94m [Transformation Prompt - {llm_model}] \033[0m : finished ...")

        output_path = output_file.replace(".json", f"_{llm_model}.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(llm_model_results, f, ensure_ascii=False, indent=4, sort_keys=True)

        output_all[llm_model] = llm_model_results

    return output_all

def restructure_solution_by_component(
    input_json_path, prompt_text_type="ppt_transformation_base", output_json_path=None):
    """
    Restructures the structured part from the prompt (by default 'ppt_transformation_base') regrouped by:
    component_category → change_operation → spatial_hierarchy → list of rule_ids
    """
    
    if not os.path.exists(input_json_path):
        raise FileNotFoundError(f"Input JSON file not found: {input_json_path}")
    if output_json_path is None:
        output_json_path = input_json_path.replace(".json", "_by_component.json")

    with open(input_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    result = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))

    for rule_id, rule_info in data.items():
        for item in rule_info.get(prompt_text_type, []):
            c = item["component_category"]
            o = item["change_operation"]
            s = item["spatial_hierarchy"]
            result[c][o][s].add(rule_id)

    # Convert to regular dict with sorted lists
    structured = {
        c: {
            o: {
                s: sorted(list(rule_ids))
                for s, rule_ids in op_data.items()
            }
            for o, op_data in comp_data.items()
        }
        for c, comp_data in result.items()
    }

    if output_json_path:
        with open(output_json_path, 'w', encoding='utf-8') as f_out:
            json.dump(structured, f_out, indent=2, sort_keys=True)

    return structured

def main(
    llm_models=None, # has to be a list, even if single model is used.
    ):
    """
    llm_models: List of LLM models to use for proposal generation.
    mode: 
        - "call-prompt" for generating proposals,
        - "extract-prompt" for loading existing proposals.
    ...
    """
    
    print_step()
    
    if llm_models is None:
        llm_models = project_config.OPENAI_MODEL

    # Ensure llm_models is always a list
    if isinstance(llm_models, str):
        llm_models = [llm_models]
    
    # step 0: load the paths and formatted file names.
    load_dotenv()
    rule_path, solution_path = load_paths()
    rule_text_file = os.path.join(rule_path, 'regulation_and_resolution.json')
    regulation_data = load_regulation_text(rule_text_file)
    solution_output_file = os.path.join(solution_path, 'resolution.json')

    # step 1: Call prompts to structure the data
    propose_solutions_with_prompt(regulation_data, solution_output_file, llm_models)
    
    # step 2: Resturcture the solution by component - type - application scope.
    # -> resolution_gpt-4o-mini_by_component.json & resolution_gpt-4o_by_component.json
    for llm_model in llm_models:
        # direct read the file by naming conventions.
        llm_model_proposal_path = solution_output_file.replace(".json", f"_{llm_model}.json")
        restructure_solution_by_component(llm_model_proposal_path)