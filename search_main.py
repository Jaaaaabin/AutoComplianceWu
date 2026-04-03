"""
Data Preprocessing and Staged Greedy Search for Beam Search
"""

import hashlib
import json
from pathlib import Path
from typing import Dict
from Interfaces.pipeline.beam_search import load_datasets, run_staged_search

PROJECT_ROOT = Path(__file__).parent
DIR_RESULTS_EVA = PROJECT_ROOT / "res" / "results"
DIR_RESULTS_COMBO = PROJECT_ROOT / "res" / "results_combo"
JSON_EVA_FOR_COMO = 'results_summary_IBC7_ini1_adj1_need2_ablationadjust0.json'
JSON_CONFLICTS = 'conflicts_summary.json'

N_COMBINATIONS = 20
TOP_K = 3
SEED = 2024
VERBOSE = True

def export_restructured_data(datasets: Dict, output_file: str = 'restructured_data.json'):
    """
    Export restructured data in a format optimized for beam search.
    """
    export_data = {}

    for dataset_name, data in datasets.items():
        stages_data = []

        for stage in data.stages:
            stage_dict = {
                'priority': stage.priority,
                'mother_key': stage.mother_key,
                'keys': stage.keys,
                'solutions': stage.solutions_map
            }
            stages_data.append(stage_dict)

        export_data[dataset_name] = {
            'stages': stages_data,
            'metadata': {
                'total_stages': len(stages_data),
                'total_steps': data.get_total_steps()
            }
        }

    with open(output_file, 'w') as f:
        json.dump(export_data, f, indent=2)

    print(f"✓ Restructured data saved to {output_file}")


def generate_combo_key(operations: list) -> str:
    op_ids = sorted(op["operation_id"] for op in operations)
    digest = hashlib.sha256(",".join(op_ids).encode()).hexdigest()[:12]
    return f"opset_{digest}"


def resolve_combinations(staged_results: Dict, operations: Dict) -> tuple:
    """
    Expand staged combinations into full operation objects.

    For each (dataset, combination), collects all unique solution IDs from
    chosen + covered, looks them up in operations_summary.json, and injects
    operation_id alongside the operation fields.

    Key format: {dataset_name}_{combo_index:04d}
    """
    resolved = {}
    mapping = {}
    for dataset_name, result in staged_results.items():
        for combo in result["combinations"]:
            entry_key = f"{dataset_name}_{combo['index']:04d}"
            # Deduplicate while preserving chosen-first order
            seen = set()
            op_ids = []
            for sol in list(combo["chosen"].values()) + list(combo["covered"].values()):
                if sol not in seen:
                    seen.add(sol)
                    op_ids.append(sol)
            op_list = sorted(
                [
                    {"operation_id": op_id, **operations[op_id]}
                    for op_id in op_ids
                    if op_id in operations
                ],
                key=lambda op: op["operation_id"],
            )
            hash_key = generate_combo_key(op_list)
            resolved[hash_key] = op_list
            mapping[hash_key] = entry_key
    return resolved, mapping


def main():
    print("Loading datasets...")
    datasets = load_datasets(DIR_RESULTS_EVA / JSON_EVA_FOR_COMO)
    print(f"✓ Loaded {len(datasets)} datasets")

    export_restructured_data(datasets, DIR_RESULTS_COMBO / 'beam_search_data.json')
    results = run_staged_search(
        conflicts_path=DIR_RESULTS_EVA / JSON_CONFLICTS,
        beam_data_path=DIR_RESULTS_COMBO / 'beam_search_data.json',
        n=N_COMBINATIONS,
        top_k=TOP_K,
        seed=SEED,
        verbose=VERBOSE,
    )

    combos_path = DIR_RESULTS_COMBO / 'staged_combinations.json'
    with open(combos_path, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"✓ Staged combinations saved to {combos_path}")
    print(f"  {len(results)} datasets × {N_COMBINATIONS} combinations each")

    with open(DIR_RESULTS_EVA / 'operations_summary.json', 'r') as f:
        operations = json.load(f)

    resolved, mapping = resolve_combinations(results, operations)

    resolved_path = DIR_RESULTS_COMBO / 'staged_combinations_resolved.json'
    with open(resolved_path, 'w') as f:
        json.dump(dict(sorted(resolved.items())), f, indent=2)
    print(f"✓ Resolved combinations saved to {resolved_path}")
    print(f"  {len(resolved)} entries")

    mapping_path = DIR_RESULTS_COMBO / 'staged_combinations_key_mapping.json'
    if mapping_path.exists():
        with open(mapping_path, 'r') as f:
            existing_mapping = json.load(f)
        added = {k: v for k, v in mapping.items() if k not in existing_mapping}
        existing_mapping.update(mapping)
        mapping = existing_mapping
        print(f"  {len(added)} new entries added to existing mapping")
    with open(mapping_path, 'w') as f:
        json.dump(mapping, f, indent=2)
    print(f"✓ Key mapping saved to {mapping_path} ({len(mapping)} total entries)")


if __name__ == "__main__":
    main()
