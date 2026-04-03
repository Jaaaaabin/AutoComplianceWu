import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime

from val_prompt.ValidationPrompt import convert_json_to_csv
from val_prompt.ValidationPrompt import main as call_val_prompt_main

# ── Run configuration ──────────────────────────────────────────────
DEFAULT_LLM_MODEL = "gpt-4o-mini"
DEFAULT_VALIDATION_FILE = "test_data.json"
DEFAULT_NUM_RUNS = 20

ACCURACY_FIELDS = [
    "regulation_clause",
    "core_component_type_number",
    "checking_variable_name",
    "checking_variable_unit",
    "required_variable_value",
    "actual_variable_value",
]


def _clean_model_name(model: str) -> str:
    return model.replace("-", "_").replace(":", "_")


def _base_name(filename: str) -> str:
    return filename.replace(".json", "")


def _results_dir() -> str:
    d = "val_prompt/val_res"
    os.makedirs(d, exist_ok=True)
    return d


def _acc_dir() -> str:
    d = "val_prompt/val_acc"
    os.makedirs(d, exist_ok=True)
    return d


# ── Single run ─────────────────────────────────────────────────────

def prompt_once(validation_filename: str, llm_model: str, run_tag: str) -> str:
    """Run LLM extraction once, save tagged JSON + CSV, return JSON path."""
    clean_model = _clean_model_name(llm_model)
    base = _base_name(validation_filename)
    res_dir = _results_dir()

    call_val_prompt_main(validation_filename=validation_filename, llm_model=llm_model)

    default_json = os.path.join(res_dir, f"{base}_results_{clean_model}.json")
    tagged_json = os.path.join(res_dir, f"{base}_results_{clean_model}_{run_tag}.json")
    os.replace(default_json, tagged_json)

    convert_json_to_csv(json_file_path=tagged_json, csv_file_path=tagged_json.replace(".json", ".csv"))

    return tagged_json


# ── Multi-run ──────────────────────────────────────────────────────

def run_multiple(n: int, validation_filename: str, llm_model: str):
    """Run prompt N times, producing N JSONs and N CSVs."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for i in range(1, n + 1):
        run_tag = f"{timestamp}_run{i:02d}"
        print(f"\n{'=' * 60}")
        print(f"  RUN {i}/{n}  [{run_tag}]")
        print(f"{'=' * 60}")
        json_path = prompt_once(validation_filename, llm_model, run_tag)
        print(f"  Saved: {json_path}")

    print(f"\n  All {n} runs complete.")


# ── Accuracy ───────────────────────────────────────────────────────

def calculate_accuracy(validation_filename: str, llm_model: str):
    """
    Load all run JSONs, collect values per entry per field across runs,
    then compute majority-vote accuracy.
    Saves both the collect JSON and the accuracy JSON.
    """
    clean_model = _clean_model_name(llm_model)
    base = _base_name(validation_filename)
    res_dir = _results_dir()

    run_files = sorted(
        f for f in os.listdir(res_dir)
        if f.startswith(base) and f.endswith(".json")
        and "_run" in f
        and "collect" not in f and "accuracy" not in f
    )
    if not run_files:
        print("No run result files found. Run: python val-llm-new.py run")
        sys.exit(1)

    all_runs = []
    for fname in run_files:
        with open(os.path.join(res_dir, fname), encoding="utf-8") as f:
            all_runs.append(json.load(f))

    n_entries = max(len(r) for r in all_runs)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ── Build collect dict ─────────────────────────────────────────
    collected = {}
    for i in range(n_entries):
        entry = {}
        for field in ACCURACY_FIELDS:
            values = []
            for run_data in all_runs:
                if i < len(run_data):
                    final = run_data[i].get("final", {})
                    val = final.get(field) if isinstance(final, dict) else None
                    values.append(val)
                else:
                    values.append(None)
            entry[field] = values
        collected[str(i + 1)] = entry

    acc_dir = _acc_dir()
    collect_path = os.path.join(acc_dir, f"{base}_collect_{clean_model}_{timestamp}.json")
    with open(collect_path, "w", encoding="utf-8") as f:
        json.dump(collected, f, indent=2, ensure_ascii=False)
    print(f"Collect saved: {collect_path}")

    # ── Majority-vote accuracy ─────────────────────────────────────
    per_entry = {}
    field_totals = {field: {"match": 0, "total": 0} for field in ACCURACY_FIELDS}

    for idx, entry in collected.items():
        per_entry[idx] = {}
        for field in ACCURACY_FIELDS:
            values = [v for v in entry[field] if v is not None]
            n_total = len(entry[field])
            if not values:
                per_entry[idx][field] = {"majority": None, "matches": 0, "total": n_total, "accuracy": None}
                continue
            majority_val, majority_count = Counter(values).most_common(1)[0]
            per_entry[idx][field] = {
                "majority": majority_val,
                "matches": majority_count,
                "total": n_total,
                "accuracy": majority_count / n_total,
            }
            field_totals[field]["match"] += majority_count
            field_totals[field]["total"] += n_total

    overall = {}
    print(f"\n{'=' * 60}")
    print(f"  ACCURACY  ({len(all_runs)} runs, {n_entries} entries, majority vote)")
    print(f"{'=' * 60}")
    for field in ACCURACY_FIELDS:
        m, t = field_totals[field]["match"], field_totals[field]["total"]
        rate = m / t if t else None
        overall[field] = {"match": m, "total": t, "accuracy": rate}
        print(f"  {field}: {m}/{t}  ({rate*100:.1f}%)" if rate is not None else f"  {field}: N/A")

    accuracy_path = os.path.join(acc_dir, f"{base}_accuracy_{clean_model}_{timestamp}.json")
    with open(accuracy_path, "w", encoding="utf-8") as f:
        json.dump({"overall": overall, "per_entry": per_entry}, f, indent=2, ensure_ascii=False)
    print(f"\n  Accuracy saved: {accuracy_path}")

    # ── CSV output ─────────────────────────────────────────────────
    csv_path = accuracy_path.replace(".json", ".csv")
    header = ["idx"] + [f"{f}_majority" for f in ACCURACY_FIELDS] + [f"{f}_accuracy" for f in ACCURACY_FIELDS]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for idx, entry in per_entry.items():
            row = [idx]
            row += [entry[field]["majority"] for field in ACCURACY_FIELDS]
            row += [
                f"{entry[field]['accuracy']*100:.1f}%" if entry[field]["accuracy"] is not None else ""
                for field in ACCURACY_FIELDS
            ]
            writer.writerow(row)
        # Overall row
        writer.writerow([])
        overall_row = ["OVERALL"] + [""] * len(ACCURACY_FIELDS)
        overall_row += [
            f"{overall[field]['accuracy']*100:.1f}%" if overall[field]["accuracy"] is not None else ""
            for field in ACCURACY_FIELDS
        ]
        writer.writerow(overall_row)
    print(f"  CSV saved:      {csv_path}")


# ── CLI ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    args = sys.argv[1:]
    commands = {a for a in args if not a.startswith("--")}

    num_runs = DEFAULT_NUM_RUNS
    model = DEFAULT_LLM_MODEL

    for a in args:
        if a.startswith("--runs="):
            num_runs = int(a.split("=", 1)[1])
        elif a.startswith("--model="):
            model = a.split("=", 1)[1]

    if "run" in commands:
        run_multiple(num_runs, DEFAULT_VALIDATION_FILE, model)

    if "accuracy" in commands:
        calculate_accuracy(DEFAULT_VALIDATION_FILE, model)
