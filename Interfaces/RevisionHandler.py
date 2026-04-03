import os
import json
import pandas as pd
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from typing import List, Dict, Any, Optional, Tuple
from Interfaces.utils import get_project_root, str_to_float
from Interfaces.utils import RED, GREEN, BLUE, RESET

class RevisionHandler:
    """
    Analyzes issues across multiple models to create ensemble summaries.
    """
    
    def __init__(
        self, 
        revision_round: int, 
        tracking_test_name: str):
        
        self.info_issue_tracker = None
        self.revision_round = revision_round
        self.model_ids = []

        self.list_keys_initial_issue = []
        self.solutions_for_initial_issues = defaultdict(list)

        self.reference_model = None
        self.track_by_issue = {}
        self.track_by_operation = {}
        
        self.issues_root = os.path.join(get_project_root(), 'data_from_checks', 'res', 'issues')

        if tracking_test_name:
            self.issue_revision_tracking_path = os.path.join(
                get_project_root(), 'res', 'engines', tracking_test_name, 'revision_tracking.json')
        else:
            self.issue_revision_tracking_path = os.path.join(
                get_project_root(), 'data_from_checks', 'res', 'revision_tracking.json')

    # ------------------------------------------------------------------------------------
    # TODO: load the issue information from the specific model folder pieces.
    # final_files = [f for f in os.listdir(folder_path) if 'final' in f and f.endswith('.json')]
    # this is kind of hardcoded. to be improved.
    def _load_issues_from_model_folder(self, model_folder: str) -> List[Dict[str, Any]]:
        
        """
        Load issues from a specific model folder by auto-detecting the 'final' JSON file.
        Args:
            model_folder (str): Model folder name (e.g., "0000", "0001")
        Returns:
            List[Dict[str, Any]]: List of issues from the model
        """
        folder_path = os.path.join(self.issues_root, model_folder)
        if not os.path.isdir(folder_path):
            print(f"Warning: Model folder not found: {folder_path}")
            return []
        # Find the first file containing 'final' and ending with .json
        final_files = [f for f in os.listdir(folder_path) if 'final' in f and f.endswith('.json')]
        if not final_files:
            print(f"Warning: No 'final' JSON file found in {folder_path}")
            return []
        issues_file = os.path.join(folder_path, final_files[0])
        try:
            with open(issues_file, 'r', encoding='utf-8') as f:
                issues = json.load(f)
            return issues
        except Exception as e:
            print(f"Error loading issues for model {model_folder}: {e}")
            return []
        
    # pieces
    def _extract_issue_key_fields(
        self, issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        
        key_fields = [
            'regulation_clause',
            'core_component_GUID',
            'bcf_id',
            'actual_variable_value',
            'required_variable_value'
            ]
        
        extracted_issues = []
        for issue in issues:
            extracted_issue = {field: issue.get(field, '') for field in key_fields}
            extracted_issues.append(extracted_issue)
        return extracted_issues
    
    # main functions.
    def create_analysis_pool(
        self,
        model_folders: Optional[List[str]] = None,
        uids_models: Optional[List[str]] = None,
        reference_model: Optional[str] = None) -> pd.DataFrame:
        """
        Enumerates model folders, loads issues, extracts fields, builds self.info_issue_tracker,
        and sets the reference model for issue tracking.
        """

        if model_folders is None:

            model_folders = [f for f in os.listdir(self.issues_root)
                           if os.path.isdir(os.path.join(self.issues_root, f))]

            if uids_models:
                if reference_model and reference_model not in uids_models:
                    uids_models = [reference_model] + uids_models
                model_folders = [f for f in model_folders if Path(f).stem in uids_models]
            else:
                print(f"\033[1m\033[91m [Aborted] \033[0m No model UIDs provided. Aborting analysis pool creation.")
                return

            model_folders.sort()

        print("{}[RevisionHandler]{} Analyzing {} {} operation result folders {} in total (including reference model)".format(BLUE, RESET, RED, len(model_folders), RESET))

        self.model_ids = model_folders
        all_issues = []

        for model_folder in model_folders:

            # print(f"Loading issues from model: {model_folder}")
            model_issues = self._load_issues_from_model_folder(model_folder)
            if model_issues:
                extracted_issues = self._extract_issue_key_fields(model_issues)
                for issue in extracted_issues:
                    issue['model'] = model_folder
                    issue['source_file'] = 'auto_detected_final_json'

                all_issues.extend(extracted_issues)

        df = pd.DataFrame(all_issues)
        if not df.empty:
            column_order = [
                'model',
                'bcf_id',
                'regulation_clause',
                'core_component_GUID',
                'actual_variable_value',
                'required_variable_value',
                'source_file']
            # Only include columns that exist in the dataframe
            existing_columns = [col for col in column_order if col in df.columns]
            df = df[existing_columns]

        self.info_issue_tracker = df

        # ------------------------------------------------------------------------------------
        # Set reference model + sanity checks (formerly set_issue_tracking_reference_model)
        if self.info_issue_tracker.empty:
            print(f"\033[1m\033[91m Error: \033[0m No data found for ensemble analysis")
            return

        models_sorted = sorted(self.info_issue_tracker['model'].unique())

        if reference_model is None:
            ValueError(f"\033[1m\033[93m Warning: \033[0m No reference model specified. Using default logic.")
        elif reference_model not in models_sorted:
            ValueError(f"\033[1m\033[93m Warning: \033[0m Specified reference model '{reference_model}' not found in data.")

        print(f"\033[1m\033[94m [Reference Model] \033[0m Using '{reference_model}' as reference point")
        self.reference_model = reference_model

        # clean the tracking data by excluding the unknown values in the column of 'core_component_GUID'.
        self._clean_info_issue_tracker()

    # ------------------------------------------------------------------------------------
    # setup the reference for tracking the issue.
    # pieces
    def _clean_info_issue_tracker(self, col_name: str = 'core_component_GUID'):
        """
        Drops rows where the given column is empty/blank.
        """
        df = self.info_issue_tracker
        df_cleaned = df.dropna(subset=[col_name])
        df_cleaned = df_cleaned[df_cleaned[col_name].astype(str).str.strip() != '']
        self.info_issue_tracker = df_cleaned.reset_index(drop=True)
    
    # ------------------------------------------------------------------------------------
    # issue tracking and analysis by comparing it with the reference model (initial model)
    # pieces
    
    def _print_summary_by_existing_issues(
        self,
        tracked_issues: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]], 
        models_sorted: List[str], reference_model: str
        ) -> None:
        
        def _to_float(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None

        print("=" * 80)
        print("\n\033[1m\033[94m [Summary of the tracked existing Issues] \033[0m")
        print("=" * 80)
        
        for key, model_values in tracked_issues.items():
            guid, clause = key
            ref_val = model_values.get(reference_model, None)

            print(f"\nIssue: GUID={guid}, Clause={clause}")

            if ref_val:
                print(f"  [Reference {reference_model}] actual={ref_val['actual']} required={ref_val['required']} bcf_id={ref_val['bcf_id']}")
            else:
                print(f"  [Reference {reference_model}] No data")

            # Show other models compared to reference
            for model in models_sorted:
                if model == reference_model:
                    continue

                val = model_values.get(model, None)
                if not val:
                    print(f"    {model}: No data")
                    continue

                # Basic "changed" detection vs reference values
                actual_changed = val['actual'] != (ref_val['actual'] if ref_val else None)
                required_changed = val['required'] != (ref_val['required'] if ref_val else None)
                changed = actual_changed or required_changed

                status = "-"
                improvement_str = ""
                change_details = []

                if actual_changed:
                    change_details.append(f"actual: {ref_val['actual'] if ref_val else 'None'} → {val['actual']}")
                if required_changed:
                    change_details.append(f"required: {ref_val['required'] if ref_val else 'None'} → {val['required']}")

                # Compute better/worse based on distance to each model's own requirement:
                # distance := |actual - required|
                ref_actual = _to_float(ref_val['actual']) if ref_val else None
                ref_required = _to_float(ref_val['required']) if ref_val else None
                cur_actual = _to_float(val['actual'])
                cur_required = _to_float(val['required'])

                can_score = (ref_actual is not None and ref_required is not None and
                            cur_actual is not None and cur_required is not None)

                if changed and can_score and ref_val:
                    dist_ref = abs(ref_actual - ref_required)
                    dist_cur = abs(cur_actual - cur_required)

                    if dist_ref == 0.0:
                        # Reference already meets its requirement exactly
                        if dist_cur == 0.0:
                            status = "CHANGED (no improvement)"
                            improvement_str = "(still exact match)"
                        else:
                            status = "WORSE"
                            improvement_str = f"(moved away; |actual-required| now {dist_cur:.3f})"
                    else:
                        delta = dist_ref - dist_cur  # positive => better (closer)
                        pct = (delta / dist_ref) * 100.0
                        if delta > 0:
                            status = "BETTER"
                            improvement_str = f"({pct:+.1f}%)"
                        elif delta < 0:
                            status = "WORSE"
                            improvement_str = f"({pct:+.1f}%)"
                        else:
                            status = "CHANGED (no improvement)"

                else:
                    status = "CHANGED" if changed else "-"

                print(f"    {model}: actual={val['actual']} required={val['required']} bcf_id={val['bcf_id']} {status} {improvement_str}".rstrip())
                if change_details:
                    print(f"      Changes: {', '.join(change_details)}")

    def _print_summary_by_variants(self, model_old_issues, model_new_issues):
        
        """
        Ouput per-model breakdown summary.
        """
        
        print("=" * 80)
        print("\n\033[1m\033[94m [Summary of Issues by Variants] \033[0m")
        print("=" * 80)
        
        all_models = sorted(set(model_old_issues.keys()) | set(model_new_issues.keys()))
        
        for model in all_models:
            old_count = model_old_issues.get(model, 0)
            new_count = model_new_issues.get(model, 0)
            total_count = old_count + new_count
            print("  {}: {} existing issues + {} new issues = {} total".format(
                model, old_count, new_count, total_count
            ))

    def analyze_issue_tracking(
        self, 
        print_summary_by_variant: bool = True,
        print_summary_by_issue: bool = True):
        """
        Initialize issue tracking from the reference model and align issues across models.
        Returns:
            Dict[Tuple[str, str], Dict[str, Dict[str, Any]]]: Tracked issues dictionary.
        """

        tracked_issues = {}
        df = self.info_issue_tracker

        # 1) Seed from reference model
        reference_data = df[df['model'] == self.reference_model]

        initial_clauses = []
        for _, row in reference_data.iterrows():

            guid = row.get('core_component_GUID') or "NO_GUID_{}".format(row.get('bcf_id', ''))
            clause = row.get('regulation_clause', '')
            key = (guid, clause)
            
            if key not in tracked_issues:
                tracked_issues[key] = {}

            tracked_issues[key][self.reference_model] = {
                'actual': row.get('actual_variable_value'),
                'required': row.get('required_variable_value'),
                'bcf_id': row.get('bcf_id'),
                'is_reference': True
            }

            if clause not in initial_clauses:
                initial_clauses.append(clause)
            
        # record the intial
        for (k_p1, k_p2) in list(tracked_issues.keys()):
            self.list_keys_initial_issue.append("{}-{}".format(k_p2, k_p1))

        # 2) Link other models and count existing/new
        other_models_data = df[df['model'] != self.reference_model]

        # filter out the data that is irrelevant to the initial clauses.
        other_models_data = other_models_data[other_models_data['regulation_clause'].isin(initial_clauses)]

        model_old_issues = {m: 0 for m in other_models_data['model'].unique()}
        model_new_issues = {m: 0 for m in other_models_data['model'].unique()}

        for _, row in other_models_data.iterrows():
            guid = row.get('core_component_GUID') or "NO_GUID_{}".format(row.get('bcf_id', ''))
            clause = row.get('regulation_clause', '')
            key = (guid, clause)
            model = row['model']

            if key not in tracked_issues:
                tracked_issues[key] = {}

            # existing if the reference model already seeded this key
            is_existing_issue = self.reference_model in tracked_issues[key]

            tracked_issues[key][model] = {
                'actual': row.get('actual_variable_value'),
                'required': row.get('required_variable_value'),
                'bcf_id': row.get('bcf_id'),
                'is_reference': False,
                'is_new_issue': not is_existing_issue
            }

            if is_existing_issue:
                model_old_issues[model] += 1
            else:
                model_new_issues[model] += 1

        # 3) Always emit output via helpers (no printing inline here)
        models_sorted = sorted(df['model'].unique())
        self.track_by_issue = tracked_issues
        
        if print_summary_by_variant:
            self._print_summary_by_variants(model_old_issues, model_new_issues)
        if print_summary_by_issue:
            self._print_summary_by_existing_issues(tracked_issues, models_sorted, self.reference_model)
    
    def analyze_issue_status(
        self) -> Dict[str, Any]:
        """
        Analyze the status of issues across models.
        
        Args:
            df (pd.DataFrame): DataFrame with issues across models
            
        Returns:
            Dict[str, Any]: Analysis results
        """
        df = self.info_issue_tracker

        if df.empty:
            return {"error": "No data to analyze"}
        
        analysis = {
            "total_issues": len(df),
            "unique_bcf_ids": df['bcf_id'].nunique(),
            "unique_components": df['core_component_GUID'].nunique(),
            "models_analyzed": df['model'].nunique(),
            "models_list": sorted(df['model'].unique().tolist()),
            "issues_per_model": df.groupby('model').size().to_dict(),
            "component_frequency": df['core_component_GUID'].value_counts().to_dict(),
            "bcf_id_frequency": df['bcf_id'].value_counts().to_dict()
        }
        
        # Add regulation clause analysis if available
        if 'regulation_clause' in df.columns:
            analysis['regulation_clause_frequency'] = df['regulation_clause'].value_counts().to_dict()
            analysis['unique_regulation_clauses'] = df['regulation_clause'].nunique()
        
        # Analyze value comparisons if both actual and required values exist
        if 'actual_variable_value' in df.columns and 'required_variable_value' in df.columns:
            try:
                # Convert to numeric, handling non-numeric values
                df['actual_numeric'] = pd.to_numeric(df['actual_variable_value'], errors='coerce')
                df['required_numeric'] = pd.to_numeric(df['required_variable_value'], errors='coerce')
                
                # Calculate compliance status
                valid_comparisons = df.dropna(subset=['actual_numeric', 'required_numeric'])
                if not valid_comparisons.empty:
                    valid_comparisons['compliant'] = valid_comparisons['actual_numeric'] <= valid_comparisons['required_numeric']
                    analysis['compliance_summary'] = {
                        "total_comparable": len(valid_comparisons),
                        "compliant": valid_comparisons['compliant'].sum(),
                        "non_compliant": (~valid_comparisons['compliant']).sum(),
                        "compliance_rate": (valid_comparisons['compliant'].sum() / len(valid_comparisons)) * 100
                    }
            except Exception as e:
                analysis['compliance_error'] = f"Error analyzing compliance: {e}"
        
        return analysis

    def revision_planning(
        self, 
        include_metadata: bool = True) -> str:
        """
        Save tracked issues as JSON file using issue-tracking structure as main key.
        Returns:
            str: Path to the saved JSON file
        """
        
        tracked_issues = self.track_by_issue

        # Convert tracked issues to JSON-serializable format
        # IFCGUIDs have strings from '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$'
        revision_database_data = {
            "metadata": {},
            "issue": {},
            "operation":{}
            }
        
        # ------------------------------------------------------------------------------------
        # Part 1 metadata
        if include_metadata:
            revision_database_data["metadata"] = {
                "reference_model": self.reference_model,
                "initial_issue_keys":self.list_keys_initial_issue,
                "num_issues_all_seen": len(tracked_issues),
                "models": sorted(list(set(
                    model for issue_data in tracked_issues.values() 
                    for model in issue_data.keys()
                )))
            }
        
        # ------------------------------------------------------------------------------------
        # Part 2 'issue': track by issue
        # Convert tuple keys to string format for JSON serialization

        for (guid, clause_key), model_values in tracked_issues.items():

            # ENSURE clause_key exists
            if clause_key not in revision_database_data["issue"]:
                revision_database_data["issue"][clause_key] = defaultdict(dict)
            
            issue_key = "{}-{}".format(clause_key, guid)
            revision_database_data["issue"][clause_key][issue_key] = {
                "guid": guid,
                "clause": clause_key,
                "models": model_values
            }
        # ------------------------------------------------------------------------------------
        # Part 3 'operation': track by operation

        operation_track = {m: {} for m in self.model_ids}
        for clause_key, clause_val in revision_database_data["issue"].items():

            for issue_key, issue_val in clause_val.items():
                
                models = issue_val.get("models", {}) or {}
                for m in self.model_ids:

                    # Ensure model-clause-level dict exists
                    if clause_key not in operation_track[m]:
                        operation_track[m][clause_key] = defaultdict(dict)
                    
                    # Iteration
                    if m in models:
                        operation_track[m][clause_key][issue_key] = dict(models[m])  # copy data
                    else:

                        if issue_key in self.list_keys_initial_issue:
                            # from the intial_issues:
                            operation_track[m][clause_key][issue_key] = "resolve"
                            self.solutions_for_initial_issues[issue_key].append(m)
                        else:
                            # from the new issues:
                            operation_track[m][clause_key][issue_key] = "resolve-regarding-new"

        # ------------------------------------------------------------------------------------
        # assessment by operation

        # Pre-index the reference 'actual' per issue_key
        reference_actual_v_by_initial_issue = {}
        for clause_key, clause_val in revision_database_data["issue"].items():
            
            # Ensure clause-level dict exists
            for issue_key, issue_val in clause_val.items():
                models = issue_val.get("models", {}) or {}
                ref_actual = None
                
                for m_id, m_val in models.items():
                    if isinstance(m_val, dict) and m_val.get("is_reference") is True:
                        ref_actual = str_to_float(m_val.get("actual"))
                        break
                reference_actual_v_by_initial_issue[issue_key] = ref_actual if ref_actual is not None else None

        operation_assessment = defaultdict(dict)

        for model_id, all_issues in operation_track.items():

            for clause_key, issues in all_issues.items():

                model_result = {}

                for issue_key, payload in issues.items():

                    if payload == "resolve":
                        model_result[issue_key] = {
                            "label": "resolve",
                            "delta_to_required": None,
                            "distance_current": None,
                            "distance_reference": None,
                            "ref_actual": reference_actual_v_by_initial_issue.get(issue_key),
                            "actual": None,
                            "required": None,
                            "bcf_id": None
                        }
                        continue

                    elif payload == "resolve-regarding-new":
                        
                        # the revision at some point was creating new issues that didn't exist in the (initial) reference model.
                        # to continue here.
                        continue

                    # ----------------------------------------------------
                    # Must be a dict with fields
                    # [Exceptional Case] No reference actual value found
                    ref_actual = reference_actual_v_by_initial_issue.get(issue_key)
                    if ref_actual is None:
                        #No reference found for this issue
                        model_result[issue_key] = {
                            "label": "operation_has_no_reference",
                            "delta_to_required": None,
                            "distance_current": None,
                            "distance_reference": None,
                            "ref_actual": None,
                            "actual": str_to_float(payload.get("actual")),
                            "required": str_to_float(payload.get("required")),
                            "bcf_id": payload.get("bcf_id")
                        }
                        continue

                    actual = str_to_float(payload.get("actual"))
                    required = str_to_float(payload.get("required"))
                    bcf_id = payload.get("bcf_id")

                    # [Exceptional Case] Invalid actual/required values
                    if actual is None or required is None:
                        model_result[issue_key] = {
                            "label": "operation_with_invalid_values",
                            "delta_to_required": None,
                            "distance_current": None,
                            "distance_reference": None,
                            "ref_actual": ref_actual,
                            "actual": actual,
                            "required": required,
                            "bcf_id": bcf_id
                        }
                        continue

                    d_curr = round(abs(actual - required), 3)
                    d_ref = round(abs(ref_actual - required), 3)
                    delta = d_ref - d_curr              # Here a POSITIVE delta means 'the issue has been improved'.
                    delta_percent = None
                    den = abs(required) if required is not None else None
                    if den and den != 0:
                        delta_percent = delta / den

                    # Define threshold for significant change (e.g., 0.1%)
                    PROMPT_CONVERSION_THRESHOLD_PERCENT = 0.01  # 0.1%
                    if delta_percent is not None and abs(delta_percent) < PROMPT_CONVERSION_THRESHOLD_PERCENT:
                        label = "unchanged"             # Insignificant change from unit conversion.
                    elif d_curr < d_ref:
                        label = "better"                # "better-revise"
                    elif d_curr > d_ref:
                        label = "worse"                 # "worse-revise"
                    else:
                        raise ValueError("Unexpected case in issue assessment.")
                        # label = "unchanged"             # "unchanged-reject"

                    model_result[issue_key] = {
                        "label": label,
                        "delta_to_required": delta,    
                        "percent_delta_to_required": delta_percent,
                        "distance_current": d_curr,
                        "distance_reference": d_ref,
                        "ref_actual": ref_actual,
                        "actual": actual,
                        "required": required,
                        "bcf_id": bcf_id
                    }

                operation_assessment[model_id][clause_key] = model_result
            
            # PLACEHOLDER PRINTING.
            # print ("assessment finished for model {}".format(model_id))
        
        revision_database_data["operation"] = operation_assessment
        self.track_by_operation = revision_database_data["operation"]

        # Save to JSON file
        output_path = self.issue_revision_tracking_path
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(revision_database_data, f, indent=2, ensure_ascii=False)
        
        # # SAVE to JSON file time labeled.
        # # DISABLED.
        # timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        # output_path_with_time = output_path.replace('.json', f'_{self.revision_round}_{timestamp}.json')
        # with open(output_path_with_time, 'w', encoding='utf-8') as f:
        #     json.dump(revision_database_data, f, indent=2, ensure_ascii=False)