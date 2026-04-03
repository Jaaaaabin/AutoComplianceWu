import os
import ast
import json
import shutil
from pathlib import Path
from collections import defaultdict
from dotenv import load_dotenv
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed
from Interfaces.IssueExtractionPrompter import IssueExtractionPrompterChatGPT, IssueExtractionPrompterDeepSeek
from Interfaces.BcfExtractor import BcfExtractor, BcfAnalyzer, ComplianceIssue, IfcInfoProvider

from Interfaces.utils import get_project_root, print_step
from Interfaces.utils import BLUE, RED, ORANGE, RESET

from config import LLMConfig
project_config = LLMConfig()

def get_model_specific_paths(
    model_name: str,
    clean_bcfzip_temp: bool = True,
    combo_mode=False):
    """
    Return the paths for bcfzip, ifc, and log directory for a specific model from data_from_checks/res/{type}/{model_name}
    """

    project_root = get_project_root()
    
    # ==================== combo mode or not ====================
    ifc_path = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "models", f"{model_name}.ifc")
    bcfzip_path = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "res", "bcfzip", model_name, "model_check_res.bcfzip")
    
    # Clean bcfzip temp folder if requested
    if clean_bcfzip_temp:
        temp_bcfzip_dir = os.path.join(project_root, "data_from_checks", "res", "bcfzip", "temp")
        
        if os.path.exists(temp_bcfzip_dir):
            for item in os.listdir(temp_bcfzip_dir):
                item_path = os.path.join(temp_bcfzip_dir, item)
                
                try:
                    if os.path.isfile(item_path) or os.path.islink(item_path):
                        os.unlink(item_path)
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                except Exception as e:
                    print(f"Failed to delete {item_path}. Reason: {e}")
    
    return bcfzip_path, ifc_path

def extract_checking_issues(
    bcfzip_path: str, 
    ibc_rule_keys_bcf=None):
    """Extract and analyze BCF issues."""

    bcf_extractor = BcfExtractor(bcfzip_path)
    bcf_extractor.drop_topics_by_description_key('fire compartments')
    
    bcf_analyzer = BcfAnalyzer(bcf_extractor)
    bcf_analyzer.organize_bcf_topics_via_rule_keys(ibc_rule_keys_bcf)

    return bcf_analyzer

def extract_issues_with_prompt_multi(
    bcf_analyzer,
    output_file,
    llm_models,
    num_max_workers=4):
    """
    Extract existing issues from JSONusing OpenAI llm_models.
    """

    # Mapping of available llm_models
    def get_issue_extractor(llm_model, prompt_text_type):
        
        # decide which prompter to use based on the llm_model: to be updated or optimized later.
        if "gpt" in llm_model or "mini" in llm_model or "o1" in llm_model or "o3" in llm_model or "o4" in llm_model:
            return IssueExtractionPrompterChatGPT(prompt_text_type=prompt_text_type, model_type=llm_model)

        elif llm_model == "deepseek-reasoner":
            return IssueExtractionPrompterDeepSeek(prompt_text_type=prompt_text_type, model_type=llm_model)

        else:
            raise ValueError("Unknown llm model: {}".format(llm_model))
    
    def extract_issue_for_prompter(compliance_topic,llm_model):
        compliance_issue = ComplianceIssue(
            compliance_topic.id, compliance_topic.description, compliance_topic.ifc_guids
        )
        prompt_text_type = "guid_not_in_description" if compliance_issue.ifc_guids else "guid_is_in_description"
        issue_extractor = get_issue_extractor(llm_model, prompt_text_type)
        response = issue_extractor.execute_prompter(compliance_issue.description)

        return compliance_issue.id, {
            'description': compliance_issue.description,
            'ifc_guids': compliance_issue.ifc_guids,
            'response': response
        }

    output_all = {}
    for llm_model in llm_models:

        print(f"\033[1m\033[94m [Extraction Prompt - {llm_model}] \033[0m : started ...")

        llm_model_results = {}
        
        # -------------------------------------------------------------
        # parallel processing of the topics (via the same prompter).
        with ThreadPoolExecutor(max_workers=num_max_workers) as executor:
            futures = {
                executor.submit(extract_issue_for_prompter, topic, llm_model): topic
                for topic in bcf_analyzer.prioritized_topics
            }

            for future in tqdm(as_completed(futures), total=len(futures),
                               desc=f"Analyzing with {llm_model}", colour="blue"):
                comp_id, result = future.result()
                llm_model_results[comp_id] = result
        # -------------------------------------------------------------

        print(f"\033[1m\033[94m [Extraction Prompt - {llm_model}] \033[0m : finished ...")
        
        output_path = output_file.replace(".json", f"_{llm_model}.json")
        
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(llm_model_results, f, ensure_ascii=False, indent=4)

        output_all[llm_model] = llm_model_results

    return output_all

def build_standardize_compliance_issues_all(
    raw_issues,
    ifc_model_path,
    output_file_base,
    llm_models,
    rule_keys,
    consider_underlying_issue=True,
):
    """
    Processes and standardizes extracted compliance issues from multiple llm_models.
    """

    # Value conversion
    def _convertor_float_value(key: str, value):
        if key.endswith("_value"):
            try:
                return round(float(value), 2)
            except ValueError:
                return value
        return str(value)
    
    def _convert_guid_list(key: str, value):
        if key.endswith("_GUID"):
            try:
                return ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return value
        return value

    ifc_info_provider = IfcInfoProvider(ifc_model_path)

    for prpt in llm_models:

        print(f"\033[1m\033[92m [Post-Processing - {prpt}] \033[0m : started ...")

        collection_extracted_issues = raw_issues.get(prpt, {})
        all_compliance_issues = []

        for iss_k, iss_v in collection_extracted_issues.items():
            
            iss_v_only_space = ifc_info_provider.filter_space_guids(iss_v['ifc_guids'])
            compliance_issue = ComplianceIssue(
                id=iss_k,
                description=iss_v['description'],
                ifc_guids=iss_v_only_space
            )
            
            compliance_issue.disassemble_prompt_response_to_issue_parts(iss_v['response'])

            if compliance_issue.ifc_guids:

                # if the ifc guids are queries from the bcfview file, but not targeted yet
                compliance_issue.info_issue['other_component_GUID'] = compliance_issue.ifc_guids 
                matched_guid = ifc_info_provider.match_objects(
                    compliance_issue.ifc_guids,
                    compliance_issue.info_issue['core_component_type_number']
                )
                compliance_issue.info_issue['core_component_GUID'] = matched_guid

            else:
                # if the ifc guids are already attached with the 'core_component_GUID' (key).
                compliance_issue.ifc_guids = [
                    compliance_issue.info_issue['core_component_GUID']
                ]
                compliance_issue.info_issue['other_component_GUID'] = compliance_issue.info_issue['core_component_GUID']
            
            # Add BCF issue ID to the info_issue dictionary
            compliance_issue.info_issue['bcf_id'] = compliance_issue.id
            
            # ADDITIONAL-------------------------------------------------
            # Identify an underlying issue
            if consider_underlying_issue:
                if compliance_issue.info_issue["core_component_GUID"] == "":
                    if len(compliance_issue.ifc_guids) == 1:
                        print("WARNING: Identify an underlying issue.")
                        compliance_issue.info_issue["core_component_GUID"] = compliance_issue.ifc_guids[0]
                        
            all_compliance_issues.append(compliance_issue.info_issue)

        standardized_issues = [
            {key: _convertor_float_value(key, value) for key, value in issue.items()}
            for issue in all_compliance_issues
        ]
        standardized_issues = [
            {key: _convert_guid_list(key, value) for key, value in issue.items()}
            for issue in all_compliance_issues
        ]
    
        # Shorten 'regulation_clause' to the matched rule key
        for issue in standardized_issues:
            clause = issue.get("regulation_clause", "")
            matched_key = next((rk for rk in rule_keys if rk in clause), None)
            if matched_key:
                issue["regulation_clause"] = matched_key

        # Save to individual file
        output_path = output_file_base.replace(".json", f"_{prpt}.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(standardized_issues, f, ensure_ascii=False, indent=4)

        print(f"\033[1m\033[92m [Post-Processing - {prpt}] \033[0m : finished and saved to {output_path}")

def main(
    use_existing_llm_res,
    ruleset_group_label,
    uids_models=None,
    model_filename=None,
    llm_models=None,
    combo_mode=False):
    """
    Run the compliance issue extraction and analysis pipeline for one or all models.'
    """
    print_step()
    
    print(f"\033[1m\033[94m [Extraction Prompt] \033[0m Issues being processed \033[1m\033[91m \033[0m.")

    if llm_models is None:
        llm_models = project_config.OPENAI_MODEL

    # Ensure llm_models is always a list
    if isinstance(llm_models, str):
        llm_models = [llm_models]
    
    # --- Setup project paths ---
    project_root = get_project_root()
    # ==================== combo mode or not ====================
    issues_root = os.path.join(project_root, "data_from_checks_combo" if combo_mode else "data_from_checks", "res", "issues")

    # --- Load global checklist ---
    ibc_rule_checklist_path = os.path.join(project_root, "checks_with_solibri", "checklist_ibc_rules.json")
    with open(ibc_rule_checklist_path, 'r') as f:
        ibc_rules = json.load(f)

    # --- Determine models to process ---
    if model_filename:
        
        # Specify only for the initial round of check.
        model_folder_name = os.path.splitext(model_filename)[0]
        model_folders = [model_folder_name]
        print(f"\033[1m\033[94m [Extraction] \033[0m Processing specific model: {model_filename} -> folder: {model_folder_name}")
    
    else:
        # Automated selection of all existing folders.
        model_folders = [f for f in os.listdir(issues_root) if os.path.isdir(os.path.join(issues_root, f))]
        
        # iF specific unique ids of models are provided, filter the model folders accordingly.
        if uids_models:

            print("{}[Extraction]{} Counting:  {} models {} found to be processed".format(BLUE, RED, len(uids_models), RESET))
            model_folders = uids_models
            
    # --- Process each model ---
    for model_folder in model_folders:

        model_path = os.path.join(issues_root, model_folder)
        
        issue_final_results_exist = False
        if os.path.exists(model_path) and os.path.isdir(model_path):
            
            # Case: The folder exist for the model, need to check for existing final issue results (if any)
            for existing_file in os.listdir(model_path):
                
                if existing_file.startswith("issues_final") and existing_file.endswith(".json"):
                    issue_final_results_exist = True
                    # break # Can use break but it's maximum 2 files

            # If existing final results are found:
            if issue_final_results_exist:
                if use_existing_llm_res:
                    # print(f"\n============ Use the existing {ORANGE}LLM{RESET} results for: {model_folder} ============") #to uncomment
                    continue
                # else:
                #     print(f"\n============ NOT use the existing {ORANGE}LLM{RESET} results for: {model_folder} ============") #to uncomment
        
        if not os.path.exists(model_path):
            # print(f"\n============ No existing folder for extracting {ORANGE}LLM{RESET} results for: {model_folder} ============") #to uncomment
            # print(f"\n============ First creating {ORANGE}LLM{RESET} issue extraction folder for: {model_folder} ============")#to uncomment
            os.makedirs(model_path, exist_ok=True)
        # else:
        #     print(f"\n============ Proceed to extract {ORANGE}LLM{RESET} results for: {model_folder} ============")#to uncomment
        
        # Proceed with extraction and analysis
        bcfzip_path, ifc_model_path = get_model_specific_paths(model_name=model_folder, combo_mode=combo_mode)

        # ------------ Extract and analyze BCF issues ------------
        bcf_analyzer = extract_checking_issues(
            bcfzip_path,
            ibc_rule_keys_bcf=ibc_rules[f'solibri_ruleset_{ruleset_group_label}']
        )

        if not bcf_analyzer.prioritized_topics:
            print("{}[Extraction Prompt]{} No issues found for {}{}{}. Skipping LLM extraction.".format(BLUE, RESET, ORANGE, model_folder, RESET))
            continue

        file_raw_issues = os.path.join(model_path, "issues_raw.json")
        raw_issues = extract_issues_with_prompt_multi(
            bcf_analyzer, 
            file_raw_issues, 
            llm_models
        )
        
        file_final_issues = os.path.join(model_path, "issues_final.json")
        build_standardize_compliance_issues_all(
            raw_issues,
            ifc_model_path, 
            file_final_issues, 
            llm_models,
            rule_keys=ibc_rules[f'solibri_ruleset_{ruleset_group_label}']
        )
        print(f"\n============ The solibri ruleset {ORANGE}{ruleset_group_label}{RESET} is applied when extracting the ACC results for: {model_folder} ============")
        # ------------ Extract and analyze BCF issues ------------

    # --- Completion message ---
    if model_filename:
        print(f"\033[1m\033[92m Checking results have been extracted for model: {model_filename} (folder: {model_folder_name})\033[0m")
    else:
        print("\033[1m\033[92m Checking results have been extracted for all models.\033[0m")

if __name__ == "__main__":

    main()