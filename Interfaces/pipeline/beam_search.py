import json
import random
from collections import defaultdict
from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class BeamSearchStage:
    """Represents one stage in the beam search (one priority level)."""

    priority: int
    mother_key: str
    keys: List[str]
    solutions_map: Dict[str, List[str]]


class BeamSearchData:
    """Restructured data optimized for beam search."""

    def __init__(self, dataset_name: str, raw_data: Dict):
        self.dataset_name = dataset_name
        self.raw_data = raw_data
        self.stages: List[BeamSearchStage] = []
        self.priority_map = self._get_priority_map()
        self._restructure_data()

    def _get_priority_map(self) -> Dict[str, int]:
        return {
            "1009_1": 7,
            "1017_2": 6,
            "1020_2": 5,
            "1006_2_1": 4,
            "1007_1_1": 3,
            "1104_3": 2,
            "1204_2": 1
        }

    def _restructure_data(self):
        all_solutions = self.raw_data.get('all_solutions', {})
        mother_key_groups = defaultdict(lambda: {'keys': [], 'solutions': {}})

        for key, solutions in all_solutions.items():
            mother_key = key.split('-')[0]
            mother_key_groups[mother_key]['keys'].append(key)
            mother_key_groups[mother_key]['solutions'][key] = solutions

        for mother_key in sorted(self.priority_map.keys(),
                                 key=lambda x: self.priority_map[x],
                                 reverse=True):
            if mother_key in mother_key_groups:
                group = mother_key_groups[mother_key]
                stage = BeamSearchStage(
                    priority=self.priority_map[mother_key],
                    mother_key=mother_key,
                    keys=sorted(group['keys']),
                    solutions_map=group['solutions']
                )
                self.stages.append(stage)

    def get_total_steps(self) -> int:
        return sum(len(stage.keys) for stage in self.stages)


def load_datasets(filepath: str) -> Dict[str, 'BeamSearchData']:
    """Load from original results_summary JSON (has 'all_solutions' key)."""
    with open(filepath, 'r') as f:
        raw_data = json.load(f)

    datasets = {}
    for dataset_name, dataset_content in raw_data.items():
        datasets[dataset_name] = BeamSearchData(dataset_name, dataset_content)

    return datasets


def load_structured_datasets(filepath: str) -> Dict[str, 'BeamSearchData']:
    """Load from pre-structured beam_search_data.json (has 'stages' key)."""
    with open(filepath, 'r') as f:
        structured = json.load(f)

    datasets = {}
    for dataset_name, content in structured.items():
        data = object.__new__(BeamSearchData)
        data.dataset_name = dataset_name
        data.raw_data = content
        data.priority_map = {}
        data.stages = [
            BeamSearchStage(
                priority=s['priority'],
                mother_key=s['mother_key'],
                keys=s['keys'],
                solutions_map=s['solutions'],
            )
            for s in content.get('stages', [])
        ]
        datasets[dataset_name] = data

    return datasets

def staged_greedy_search(
    data: BeamSearchData,
    conflicts: Dict[str, List[str]],
    n: int = 2,
    top_k: int = 3,
    seed: Optional[int] = None,
    verbose: bool = False,
) -> Dict:
    """
    Build n combinations by processing stages in priority order (high to low).

    At each stage:
      - Cross-stage coverage: if a solution chosen in an earlier stage already
        appears in a key's candidate pool, that key is marked as covered.
      - Conflict exclusion: any candidate that conflicts with an already-chosen
        solution (per conflicts_summary.json) is hard-excluded.
      - Quasi-greedy selection: remaining candidates are scored by how many
        uncovered keys they resolve, then sampled from the top-K.

    Parameters
    ----------
    data      : BeamSearchData for one seed dataset
    conflicts : {sol_id: [conflicting_sol_id, ...]} from conflicts_summary.json
    n         : number of combinations to produce
    top_k     : pool size for quasi-greedy sampling each round
    seed      : random seed (default 2024)
    verbose   : print stage-by-stage selection and conflict details

    Returns
    -------
    {
        "n": int,
        "top_k": int,
        "seed": int,
        "combinations": [
            {"index": int, "chosen": {key: sol}, "covered": {key: sol}},
            ...
        ]
    }
    """
    resolved_seed = seed if seed is not None else 2024
    rng = random.Random(resolved_seed)

    combinations = []

    if verbose:
        print(f"\n{'='*60}")
        print(f"  dataset: {data.dataset_name}")
        print(f"{'='*60}")

    for i in range(n):
        chosen: Dict[str, str] = {}   # key -> sol, directly assigned
        covered: Dict[str, str] = {}  # key -> sol, covered by shared solution
        chosen_vals: set = set()

        if verbose:
            print(f"\n  --- Combination {i + 1} / {n} ---")

        for stage in data.stages:
            # Build reverse map: sol -> [keys in this stage]
            val_to_keys: Dict[str, List[str]] = defaultdict(list)
            for key, sols in stage.solutions_map.items():
                for sol in sols:
                    val_to_keys[sol].append(key)

            if verbose:
                print(f"\n  Stage P{stage.priority} - {stage.mother_key}  "
                      f"({len(stage.keys)} keys)")

            # --- Cross-stage coverage ---
            locally_resolved: set = set()
            for key in stage.keys:
                pool = stage.solutions_map.get(key, [])
                overlap = chosen_vals.intersection(pool)
                if overlap:
                    covering_sol = next(iter(overlap))
                    covered[key] = covering_sol
                    locally_resolved.add(key)
                    if verbose:
                        print(f"    [cross-stage covered]  {key}")
                        print(f"                           <- {covering_sol}")

            if verbose and not locally_resolved:
                print(f"    [cross-stage coverage]  none")

            # --- Quasi-greedy intra-stage assignment ---
            round_idx = 0
            stage_had_conflicts = False
            while True:
                unresolved = [
                    k for k in stage.keys
                    if k not in locally_resolved and k not in chosen
                ]
                if not unresolved:
                    break

                unresolved_set = set(unresolved)
                round_idx += 1

                # Score each candidate; track conflict-excluded ones for logging
                scored = []
                conflict_excluded = []
                seen = set()
                for k in unresolved:
                    for sol in stage.solutions_map.get(k, []):
                        if sol in seen or sol in chosen_vals:
                            continue
                        seen.add(sol)
                        blocking = [
                            c for c in conflicts.get(sol, []) if c in chosen_vals
                        ]
                        if blocking:
                            conflict_excluded.append((sol, blocking))
                            stage_had_conflicts = True
                            continue
                        cov = sum(
                            1 for key in val_to_keys.get(sol, [])
                            if key in unresolved_set
                        )
                        if cov == 0:
                            continue
                        scored.append((sol, cov))

                if verbose and conflict_excluded:
                    print(f"    [round {round_idx} conflict exclusions]")
                    for sol, blockers in conflict_excluded:
                        print(f"      {sol}  blocked by {blockers}")

                if not scored:
                    if verbose:
                        print(f"    [round {round_idx}]  no valid candidates — stopping")
                    break

                # Sort: coverage desc, then alphabetical for determinism
                scored.sort(key=lambda x: (-x[1], x[0]))
                top_pool = [s[0] for s in scored[:top_k]]
                best = rng.choice(top_pool)

                if verbose:
                    top_display = [f"{s}(cov={c})" for s, c in scored[:top_k]]
                    print(f"    [round {round_idx} top-{top_k}]  {top_display}")
                    print(f"    [round {round_idx} picked]   {best}")

                # Assign to the lowest-sorted uncovered key that has this solution
                primary_key = min(
                    (k for k in unresolved if best in stage.solutions_map.get(k, [])),
                    default=None,
                )
                if primary_key is None:
                    break

                chosen[primary_key] = best
                chosen_vals.add(best)

                if verbose:
                    print(f"      -> chosen:  {primary_key}")

                # Intra-stage coverage: other keys in this stage that best resolves
                for k in val_to_keys.get(best, []):
                    if k in unresolved_set and k != primary_key:
                        covered[k] = best
                        locally_resolved.add(k)
                        if verbose:
                            print(f"      -> covered: {k}  (intra-stage)")

            if verbose and not stage_had_conflicts:
                print(f"    [conflicts]  none")

        combinations.append({
            "index": i + 1,
            "chosen": chosen,
            "covered": covered,
        })

        if verbose:
            print(f"\n  -> {len(chosen)} chosen, {len(covered)} covered")

    return {
        "n": n,
        "top_k": top_k,
        "seed": resolved_seed,
        "combinations": combinations,
    }


def run_staged_search(
    beam_data_path: str,
    conflicts_path: str,
    n: int = 2,
    top_k: int = 3,
    seed: int = 2024,
    verbose: bool = False,
) -> Dict:
    """
    Run staged_greedy_search on all datasets in beam_search_data.json.

    Returns {dataset_name: search_result, ...}
    """
    datasets = load_structured_datasets(beam_data_path)

    with open(conflicts_path, 'r') as f:
        conflicts = json.load(f)

    results = {}
    for dataset_name, data in datasets.items():
        results[dataset_name] = staged_greedy_search(
            data, conflicts, n=n, top_k=top_k, seed=seed, verbose=verbose
        )

    return results
