"""
Validation metrics for LLM-based issue extraction results.

Four validation dimensions:
  1. Schema Adherence     — correct keys and types in final dict
  2. Field Completeness   — meaningful (non-empty, non-"None") values
  3. Semantic Consistency — values make internal sense and align with input
  4. Field-level Accuracy — values match heuristic ground truth from input
"""

import json
import re
from typing import Any, Dict, List, Tuple

# ── Schema constants ──────────────────────────────────────────────────────────

EXPECTED_STR_FIELDS = [
    "regulation_clause",
    "core_component_type",
    "core_component_type_number",
    "core_component_GUID",
    "checking_variable_name",
    "checking_variable_unit",
    "required_variable_value",
    "actual_variable_value",
    "bcf_id",
]
EXPECTED_LIST_FIELDS = ["other_component_GUID"]
EXPECTED_FIELDS = EXPECTED_STR_FIELDS + EXPECTED_LIST_FIELDS

# Fields structurally absent in Solibri data — excluded from completeness by default
SOLIBRI_ABSENT_FIELDS = {"regulation_clause", "core_component_GUID", "bcf_id", "other_component_GUID"}

KNOWN_UNITS = {"%", "m", "m²", "m³", "mm", "cm", "sq ft", "ft", "in", "sqm", "sqft", ""}


# ── 1. Schema Adherence ───────────────────────────────────────────────────────

def check_schema_adherence(final: Dict[str, Any]) -> Dict[str, Any]:
    """Check that final dict has all expected keys with correct types."""
    if "error" in final:
        return {
            "valid": False,
            "parse_error": True,
            "missing_keys": [],
            "extra_keys": [],
            "type_errors": [],
        }

    present = set(final.keys())
    expected = set(EXPECTED_FIELDS)

    missing_keys = sorted(expected - present)
    extra_keys = sorted(present - expected)

    type_errors = []
    for field in EXPECTED_STR_FIELDS:
        if field in final and not isinstance(final[field], str):
            type_errors.append(field)
    for field in EXPECTED_LIST_FIELDS:
        if field in final and not isinstance(final[field], list):
            type_errors.append(field)

    return {
        "valid": not missing_keys and not extra_keys and not type_errors,
        "parse_error": False,
        "missing_keys": missing_keys,
        "extra_keys": extra_keys,
        "type_errors": type_errors,
    }


def evaluate_schema_adherence(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate schema adherence across all results."""
    item_results = [check_schema_adherence(item["final"]) for item in results]
    total = len(item_results)
    valid_count = sum(1 for r in item_results if r["valid"])
    parse_error_count = sum(1 for r in item_results if r["parse_error"])

    return {
        "total": total,
        "valid_count": valid_count,
        "valid_rate": round(valid_count / total, 4) if total else 0,
        "parse_error_count": parse_error_count,
        "items": item_results,
    }


# ── 2. Field Completeness ─────────────────────────────────────────────────────

def _is_filled(value: Any) -> bool:
    """Return True if a value is considered non-empty."""
    if isinstance(value, list):
        return len(value) > 0
    if isinstance(value, str):
        return value not in ("", "None")
    return value is not None


def check_field_completeness(
    final: Dict[str, Any], exclude_absent: bool = True
) -> Dict[str, Any]:
    """Check which fields are populated with meaningful values."""
    if "error" in final:
        return {"filled_fields": [], "empty_fields": list(EXPECTED_FIELDS), "completeness": 0.0}

    fields_to_check = [
        f for f in EXPECTED_FIELDS
        if not (exclude_absent and f in SOLIBRI_ABSENT_FIELDS)
    ]

    filled = [f for f in fields_to_check if _is_filled(final.get(f))]
    empty = [f for f in fields_to_check if not _is_filled(final.get(f))]

    return {
        "filled_fields": filled,
        "empty_fields": empty,
        "completeness": round(len(filled) / len(fields_to_check), 4) if fields_to_check else 0.0,
    }


def evaluate_field_completeness(
    results: List[Dict[str, Any]], exclude_absent: bool = True
) -> Dict[str, Any]:
    """Aggregate field completeness across all results."""
    item_results = [check_field_completeness(item["final"], exclude_absent) for item in results]
    total = len(item_results)
    avg_completeness = sum(r["completeness"] for r in item_results) / total if total else 0.0

    fields_to_check = [
        f for f in EXPECTED_FIELDS
        if not (exclude_absent and f in SOLIBRI_ABSENT_FIELDS)
    ]
    per_field_rate = {
        field: round(
            sum(1 for r in item_results if field in r["filled_fields"]) / total, 4
        ) if total else 0.0
        for field in fields_to_check
    }

    return {
        "total": total,
        "avg_completeness": round(avg_completeness, 4),
        "per_field_fill_rate": per_field_rate,
        "items": item_results,
    }


# ── 3. Semantic Consistency ───────────────────────────────────────────────────

def _try_parse_float(value: str) -> Tuple[bool, float]:
    """Attempt to parse a string as float. Returns (success, parsed_value)."""
    try:
        return True, float(value)
    except (ValueError, TypeError):
        return False, 0.0


def _value_in_input(value: str, input_text: str) -> bool:
    """Check whether a numeric string value appears in the input text."""
    if not value or value in ("None", ""):
        return False
    try:
        numeric = float(value)
        return (
            str(numeric) in input_text
            or f"{numeric:.2f}" in input_text
            or value in input_text
        )
    except ValueError:
        return value.lower() in input_text.lower()


def check_semantic_consistency(item: Dict[str, Any]) -> Dict[str, Any]:
    """Run semantic consistency checks on one result item."""
    final = item["final"]
    input_text = item["input"]

    if "error" in final:
        return {"consistent": False, "checks": {}, "parse_error": True}

    checks: Dict[str, bool] = {}

    req_ok, _ = _try_parse_float(final.get("required_variable_value", ""))
    act_val = final.get("actual_variable_value", "")
    act_ok, _ = _try_parse_float(act_val)

    checks["required_value_is_numeric"] = req_ok
    # actual is allowed to be "None" when not available in the input
    checks["actual_value_is_numeric"] = act_ok or act_val in ("None", "")

    checks["required_value_in_input"] = _value_in_input(
        final.get("required_variable_value", ""), input_text
    )
    checks["actual_value_in_input"] = _value_in_input(act_val, input_text)

    type_num = final.get("core_component_type_number", "")
    checks["type_number_in_input"] = bool(
        type_num and type_num not in ("None", "") and type_num in input_text
    )

    checks["unit_is_known"] = final.get("checking_variable_unit", "") in KNOWN_UNITS

    return {
        "consistent": all(checks.values()),
        "checks": checks,
        "parse_error": False,
    }


def evaluate_semantic_consistency(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate semantic consistency across all results."""
    item_results = [check_semantic_consistency(item) for item in results]
    total = len(item_results)
    consistent_count = sum(1 for r in item_results if r["consistent"])

    check_keys = [
        "required_value_is_numeric",
        "actual_value_is_numeric",
        "required_value_in_input",
        "actual_value_in_input",
        "type_number_in_input",
        "unit_is_known",
    ]
    per_check_rate = {
        key: round(
            sum(1 for r in item_results if r["checks"].get(key, False)) / total, 4
        ) if total else 0.0
        for key in check_keys
    }

    return {
        "total": total,
        "consistent_count": consistent_count,
        "consistency_rate": round(consistent_count / total, 4) if total else 0,
        "per_check_pass_rate": per_check_rate,
        "items": item_results,
    }


# ── 4. Field-level Accuracy ───────────────────────────────────────────────────

_COMPONENT_PATTERN = re.compile(r'\b([A-Z][A-Z0-9 \-#\.]*)\[(\w+)\]')
_NUMBER_PATTERN = re.compile(r'[-+]?\d+(?:[.,]\d+)?')


def _extract_heuristic_ground_truth(input_text: str) -> Dict[str, Any]:
    """
    Heuristically extract ground truth fields from a Solibri input description.
    Returns a dict with best-guess values for extractable fields only.
    """
    gt: Dict[str, Any] = {}

    # Component type + number: first "TYPE[NUMBER]" match (primary component)
    matches = _COMPONENT_PATTERN.findall(input_text)
    if matches:
        gt["core_component_type"] = matches[0][0].strip()
        gt["core_component_type_number"] = matches[0][1].strip()

    # All numeric values present in the input (for soft numeric matching)
    gt["_all_numbers"] = _NUMBER_PATTERN.findall(input_text)

    return gt


def _fuzzy_type_match(extracted: str, gt_type: str) -> bool:
    """Allow partial / abbreviation match for component type strings."""
    if not extracted or not gt_type:
        return False
    e = extracted.lower().strip()
    g = gt_type.lower().strip()
    return e == g or e in g or g in e


def _numeric_match(extracted: str, all_numbers: List[str]) -> bool:
    """Check if the extracted numeric value appears among numbers in the input."""
    if not extracted or extracted in ("None", ""):
        return False
    try:
        val = float(extracted.replace(",", "."))
        for n in all_numbers:
            try:
                if abs(float(n.replace(",", ".")) - val) < 0.01:
                    return True
            except ValueError:
                continue
    except ValueError:
        pass
    return False


def check_field_accuracy(item: Dict[str, Any]) -> Dict[str, Any]:
    """Check field-level accuracy against heuristic ground truth from input."""
    final = item["final"]
    input_text = item["input"]

    if "error" in final:
        return {"accuracy": {}, "ground_truth": {}, "parse_error": True}

    gt = _extract_heuristic_ground_truth(input_text)
    all_numbers: List[str] = gt.pop("_all_numbers", [])

    accuracy: Dict[str, bool] = {}

    if "core_component_type" in gt:
        accuracy["core_component_type"] = _fuzzy_type_match(
            final.get("core_component_type", ""), gt["core_component_type"]
        )

    if "core_component_type_number" in gt:
        accuracy["core_component_type_number"] = (
            final.get("core_component_type_number", "") == gt["core_component_type_number"]
        )

    accuracy["actual_variable_value"] = _numeric_match(
        final.get("actual_variable_value", ""), all_numbers
    )
    accuracy["required_variable_value"] = _numeric_match(
        final.get("required_variable_value", ""), all_numbers
    )

    return {"accuracy": accuracy, "ground_truth": gt, "parse_error": False}


def evaluate_field_accuracy(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate field-level accuracy across all results."""
    item_results = [check_field_accuracy(item) for item in results]
    total = len(item_results)

    accuracy_keys = [
        "core_component_type",
        "core_component_type_number",
        "actual_variable_value",
        "required_variable_value",
    ]
    per_field_accuracy = {}
    for key in accuracy_keys:
        applicable = [r for r in item_results if key in r["accuracy"]]
        matched = sum(1 for r in applicable if r["accuracy"][key])
        per_field_accuracy[key] = {
            "match_count": matched,
            "applicable_count": len(applicable),
            "match_rate": round(matched / len(applicable), 4) if applicable else None,
        }

    return {
        "total": total,
        "per_field_accuracy": per_field_accuracy,
        "items": item_results,
    }


# ── Runner ────────────────────────────────────────────────────────────────────

def run_all_validations(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run all four validations and return a combined report."""
    return {
        "schema_adherence": evaluate_schema_adherence(results),
        "field_completeness": evaluate_field_completeness(results),
        "semantic_consistency": evaluate_semantic_consistency(results),
        "field_accuracy": evaluate_field_accuracy(results),
    }


def load_and_validate(json_file_path: str) -> Dict[str, Any]:
    """Load a results JSON file and run all four validations."""
    with open(json_file_path, "r", encoding="utf-8") as f:
        results = json.load(f)
    return run_all_validations(results)
