"""
Evaluator class for loading, processing, and analyzing experimental results.

Pipeline:
    1. load_results()   → extract raw data from pkl files
    2. process_results() → build tidy DataFrame for analysis
    3. visualize()      → generate plots (to be implemented)
"""
import re
import json
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple, Optional, Any

import os
import random
import dill
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from tqdm import tqdm

# ============ Collector ============
class EvaluationCollector:
    """
    Evaluator for experimental results stored in pkl files.
    
    Workflow:
        1. Initialize with directories and keys to parse
        2. Load raw results from pkl files
        3. Process results into structured DataFrame
        4. Visualize results (plot methods)
    
    Parameters
    ----------
    base_dir : str or Path
        Directory containing engine subdirectories with pkl files
    output_dir : str or Path
        Directory for saving outputs (results/, figures/)
    keys : List[str]
        List of factor names to extract from subfolder names
        (e.g., ["ini", "react", "group", "issue"])
    exclude_filters : List[str], optional
        List of substring filters. Any subfolder name containing
        any of these strings will be excluded from analysis.
        (e.g., ["test", "debug", "backup"])
    """
    
    def __init__(
        self,
        base_dir: str | Path,
        output_dir: str | Path,
        keys: List[str],
        exclude_filters: Optional[List[str]] = None
    ):

        """Initialize Evaluator with required parameters."""

        self.base_dir = Path(base_dir)
        self.output_dir = Path(output_dir)

        self.keys = keys
        self.exclude_filters = exclude_filters if exclude_filters else []
        
        # Internal state
        self.results: Dict[str, Any] = {}
        self.df: Optional[pd.DataFrame] = None
        self.x_col: Optional[str] = None
        self.x_label: Optional[str] = None

        # Save-operations cache (populated during load_results to avoid a second traversal)
        self._save_ops_merged: Dict[str, Any] = {}
        self._save_ops_conflicts: list = []
        self._save_ops_n_files: int = 0
        self._save_ops_collected: bool = False
        
        # Compile regex patterns for each key
        self.regexes = self._compile_regexes()
        
        # Validate setup
        self.validate_setup()
    
    def _compile_regexes(self) -> Dict[str, re.Pattern]:
        """
        Compile regex patterns for each key.
        
        Pattern format: {key}(\d+) for most keys
        Special handling for 'issue': (\d+)issue
        """
        patterns = {}
        for key in self.keys:
            if key.lower() == "issue":
                # Special pattern: digits before "issue"
                patterns[key] = re.compile(r"(\d+)issue", re.IGNORECASE)
            else:
                # Standard pattern: key followed by digits
                patterns[key] = re.compile(rf"{key}(\d+)", re.IGNORECASE)
        return patterns
    
    def validate_setup(self):
        """Validate that directories exist and configuration is valid."""
        if not self.base_dir.exists():
            raise ValueError(f"Base directory does not exist: {self.base_dir}")
        
        if not self.keys:
            raise ValueError("keys list cannot be empty")
        
        # Create output directory if it doesn't exist
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"✓ Evaluator initialized")
        print(f"  Base dir:   {self.base_dir}")
        print(f"  Output dir: {self.output_dir}")
        print(f"  Keys:       {', '.join(self.keys)}")
        if self.exclude_filters:
            print(f"  Excluded:   {', '.join(self.exclude_filters)}")
    
    # ═══════════════════════════════════════════════════════════════════════
    # STEP 1: DATA EXTRACTION
    # ═══════════════════════════════════════════════════════════════════════

    def _parse_subfolder_name(self, name: str) -> Dict[str, Optional[int]]:
        """
        Parse subfolder name to extract key values.
        
        Parameters
        ----------
        name : str
            Subfolder name to parse
        
        Returns
        -------
        Dict[str, Optional[int]]
            Dictionary with keys and their extracted values (or None)
        """
        parsed = {}
        for key in self.keys:
            pattern = self.regexes[key]
            match = pattern.search(name)
            parsed[key] = int(match.group(1)) if match else None
        return parsed
    
    def _should_exclude_subfolder(self, name: str) -> bool:
        """
        Check if subfolder should be excluded based on filters.
        
        Parameters
        ----------
        name : str
            Subfolder name to check
        
        Returns
        -------
        bool
            True if subfolder should be excluded, False otherwise
        """
        if not self.exclude_filters:
            return False
        
        name_lower = name.lower()
        for filter_str in self.exclude_filters:
            if filter_str.lower() in name_lower:
                return True
        return False
    
    def _load_engine(self, pkl_path: Path) -> Any:
        """
        Load a single pkl file.
        
        Parameters
        ----------
        pkl_path : Path
            Path to pkl file
        
        Returns
        -------
        Any
            Loaded engine object
        """
        with open(pkl_path, "rb") as f:
            return dill.load(f)
    
    def _inspect_engine(self, engine: Any) -> Dict[str, Any]:
        """
        Extract relevant data from engine object.
        
        Parameters
        ----------
        engine : Any
            Loaded engine object
        
        Returns
        -------
        Dict[str, Any]
            Dictionary with 'seen' list and 'database-accept-per-issue' dict
        """
        all_mgr = getattr(engine, "all_mgr", {})
        seen = list(all_mgr.get("seen", []))
        accept_per_issue = all_mgr.get("database-accept-per-issue", {})
        accept = {k: list(v) for k, v in accept_per_issue.items()}
        return {
            "seen": seen,
            "database-accept-per-issue": accept
        }
    
    # MAIN METHOD FOR STEP 1
    def load_results(self, verbose: bool = True) -> Dict[str, Any]:
        """
        Load results from all pkl files in subdirectories.
        
        Walks through subdirectories under base_dir, loads all
        design_revision_analysis_*.pkl files, and organizes results.
        
        Parameters
        ----------
        verbose : bool, default=True
            Print progress information
        
        Returns
        -------
        Dict[str, Any]
            Results dictionary:
            {
                subfolder_name: {
                    'design_revision_analysis_0': {data},
                    'design_revision_analysis_1': {data},
                    ...
                    'count_rounds': int,
                    'count_samples': int
                },
                ...
            }
        """
        subdirs = sorted(p for p in self.base_dir.iterdir() if p.is_dir()) if self.base_dir.exists() else []
        
        if not subdirs:
            print(f"⚠ No subdirectories found under {self.base_dir}")
            return {}
        
        results = {}
        n_subdirs = 0
        n_files = 0
        n_excluded = 0
        
        for subdir in tqdm(subdirs, desc="Loading engines", unit="dir"):
            if not subdir.is_dir():
                continue

            # Collect save_operations.json for ALL subdirs (before exclusion check,
            # matching the original merge_save_operations scan scope)
            ops_file = subdir / "save_operations.json"
            if ops_file.exists():
                try:
                    with open(ops_file, "r") as f:
                        ops: Dict[str, Any] = json.load(f)
                    self._save_ops_n_files += 1
                    for op_key, op_val in ops.items():
                        if op_key in self._save_ops_merged:
                            if self._save_ops_merged[op_key] != op_val:
                                self._save_ops_conflicts.append(
                                    f"  ✗ key '{op_key}' in {subdir.name}: value mismatch"
                                )
                        else:
                            self._save_ops_merged[op_key] = op_val
                except Exception as e:
                    if verbose:
                        print(f"  ⚠ {subdir.name}/save_operations.json: {e}")

            # Check if this subfolder should be excluded
            if self._should_exclude_subfolder(subdir.name):
                n_excluded += 1
                if verbose:
                    print(f"  ⊗ {subdir.name}: excluded by filter")
                continue
            
            pkl_files = sorted(subdir.glob("design_revision_analysis_*.pkl"))
            if not pkl_files:
                if verbose:
                    print(f"  ⊘ {subdir.name}: no pkl files found")
                continue
            
            n_subdirs += 1
            entry = {}
            
            # Load each pkl file in this subdirectory
            for pkl_path in pkl_files:
                n_files += 1
                try:
                    engine = self._load_engine(pkl_path)
                    entry[pkl_path.stem] = self._inspect_engine(engine)
                    if verbose:
                        print(f"  ✓ {subdir.name}/{pkl_path.name}")
                except Exception as e:
                    entry[pkl_path.stem] = {"error": str(e)}
                    if verbose:
                        print(f"  ✗ {subdir.name}/{pkl_path.name}: {e}")
            
            # Separate raw rounds from computed summaries
            round_keys = [s for s in entry if s.startswith("design_revision_analysis_")]
            seen_counts = [
                len(entry[s]["seen"])
                for s in round_keys
                if isinstance(entry[s], dict) and "seen" in entry[s]
            ]

            # Build tidy rounds sub-dict with clean field names
            rounds = {}
            for stem in round_keys:
                idx = stem.rsplit("_", 1)[-1]
                raw = entry[stem]
                if isinstance(raw, dict) and "error" not in raw:
                    rounds[idx] = {
                        "seen": raw["seen"],
                        "accept_per_issue": raw.get("database-accept-per-issue", {}),
                    }
                else:
                    rounds[idx] = raw  # preserve error entries as-is

            # Find all_solutions from the highest-indexed round
            max_idx = max(round_keys, key=lambda s: int(s.rsplit("_", 1)[-1]), default=None)
            all_solutions: Dict[str, Any] = {}
            if max_idx and isinstance(entry.get(max_idx), dict):
                all_solutions = entry[max_idx].get("database-accept-per-issue", {})

            structured_entry = {
                "meta": {
                    "count_rounds": len(pkl_files),
                    "count_samples": max(seen_counts) if seen_counts else 0,
                    "count_solutions": {k: len(v) for k, v in all_solutions.items()},
                },
                "rounds": rounds,
                "all_solutions": all_solutions,
            }
            results[subdir.name] = structured_entry
        
        self.results = results
        self._save_ops_collected = True

        if verbose:
            print(f"\n✓ Loaded {n_files} pkl files from {n_subdirs} subdirectories")
            if n_excluded > 0:
                print(f"  ⊗ Excluded {n_excluded} subdirectories by filter")

        return results

    def load_from_json(
        self,
        json_path: Optional[Path] = None,
        verbose: bool = True,
    ) -> Dict[str, Any]:
        """
        Populate self.results from an already-exported results_summary.json
        instead of re-scanning pkl files. Use this in plot() to avoid
        redundant pkl loading when collect() has already run.

        Parameters
        ----------
        json_path : Path, optional
            Path to results_summary.json. Defaults to <output_dir>/results_summary.json.
        """
        path = Path(json_path) if json_path else self.output_dir / "results_summary.json"
        if not path.exists():
            raise FileNotFoundError(
                f"results_summary.json not found at {path}. Run collect() first."
            )
        with open(path, "r") as f:
            self.results = json.load(f)
        if verbose:
            print(f"✓ Loaded {len(self.results)} engines from {path.name}")
        return self.results

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 2: DATA PROCESSING
    # ═══════════════════════════════════════════════════════════════════════
    
    def _create_config_label(self, row: pd.Series) -> str:
        """
        Create human-readable config label from row data.
        
        Parameters
        ----------
        row : pd.Series
            Row from DataFrame with parsed key values
        
        Returns
        -------
        str
            Config label (e.g., "ini=5, react=10")
        """
        parts = []
        for key in self.keys:
            if key in row and pd.notna(row[key]):
                parts.append(f"{key}={int(row[key])}")
        
        return ", ".join(parts) if parts else row.get("engine", "unknown")
    
    def _determine_x_axis_column(self, df: pd.DataFrame) -> Tuple[str, str]:
        """
        Determine which column to use as x-axis for plots.
        
        Priority: issue > group > other keys > engine
        
        Parameters
        ----------
        df : pd.DataFrame
            DataFrame with parsed key columns
        
        Returns
        -------
        Tuple[str, str]
            (column_name, human_readable_label)
        """
        # Priority order for x-axis selection
        priority_mapping = {
            "issue": "Number of Issues",
            "group": "Group",
        }
        
        # Check priority keys first
        for key, label in priority_mapping.items():
            if key in df.columns and df[key].notna().any():
                return key, label
        
        # Check other keys
        for key in self.keys:
            if key not in priority_mapping and key in df.columns:
                if df[key].notna().any():
                    label = key.replace("_", " ").title()
                    return key, label
        
        # Default to engine name
        return "engine", "Engine"
    
    def build_dataframe(self) -> pd.DataFrame:
        """
        Build tidy DataFrame from results dictionary.
        
        Creates one row per subdirectory with:
        - engine: subdirectory name
        - count_rounds: number of pkl files
        - count_samples: maximum seen count
        - parsed keys (ini, react, group, issue, etc.)
        - config: human-readable config label
        
        Returns
        -------
        pd.DataFrame
            Tidy DataFrame ready for analysis
        """
        if not self.results:
            raise ValueError("No results loaded. Call load_results() first.")
        
        rows = []
        for name, info in self.results.items():
            if "meta" not in info:
                continue
            meta = info["meta"]

            row = {
                "engine": name,
                "count_rounds": meta["count_rounds"],
                "count_samples": meta["count_samples"],
            }
            
            # Add parsed key values
            parsed = self._parse_subfolder_name(name)
            row.update(parsed)
            
            rows.append(row)
        
        df = pd.DataFrame(rows)
        
        if df.empty:
            return df
        
        # Create config label
        df["config"] = df.apply(self._create_config_label, axis=1)
        
        # Fill NaN in key columns with -1 and convert to int for cleaner display
        for key in self.keys:
            if key in df.columns:
                df[key] = df[key].fillna(-1).astype(int)
        
        return df
    
    # MAIN METHOD FOR STEP 2
    def process_results(self, verbose: bool = True) -> pd.DataFrame:
        """
        Process raw results into structured DataFrame.
        
        Main orchestrator for Step 2:
        1. Build DataFrame from results
        2. Determine x-axis column
        3. Store processed data in instance
        
        Parameters
        ----------
        verbose : bool, default=True
            Print processing information
        
        Returns
        -------
        pd.DataFrame
            Processed DataFrame
        """
        if not self.results:
            raise ValueError("No results to process. Call load_results() first.")
        
        # Build DataFrame
        df = self.build_dataframe()
        
        if df.empty:
            print("⚠ No valid data found to process")
            return df
        
        # Determine x-axis
        x_col, x_label = self._determine_x_axis_column(df)
        
        # Store in instance
        self.df = df
        self.x_col = x_col
        self.x_label = x_label
        
        if verbose:
            print(f"\n✓ Processed {len(df)} experiments")
            print(f"  X-axis: {x_label} ({x_col})")
            print(f"  Configs: {df['config'].nunique()}")
            print(f"\nDataFrame preview:")
            print(df.to_string(index=False))
        
        return df
    
    # ═══════════════════════════════════════════════════════════════════════
    # STEP 3: DATA EXPORTING
    # ═══════════════════════════════════════════════════════════════════════

    # MAIN METHOD FOR STEP 3
    def export_results(
        self,
        format: str = "both",
        verbose: bool = True
    ) -> None:
        """
        Export results to JSON and/or CSV files.
        
        Parameters
        ----------
        format : str, default='both'
            Export format: 'json', 'csv', or 'both'
        verbose : bool, default=True
            Print export information
        """
        if not self.results:
            raise ValueError("No results to export. Call load_results() first.")
        
        results_dir = self.output_dir
        results_dir.mkdir(parents=True, exist_ok=True)
        
        # Export JSON summary (meta + all_solutions only — rounds can be large)
        if format in ("json", "both"):
            json_path = results_dir / "results_summary.json"
            exportable = {
                name: {
                    "meta": entry["meta"],
                    "all_solutions": entry.get("all_solutions", {}),
                }
                for name, entry in self.results.items()
                if "meta" in entry
            }
            with open(json_path, "w") as f:
                json.dump(exportable, f, indent=2, default=str)
            if verbose:
                print(f"✓ Exported JSON: {json_path}")
        
        # Export CSV counts
        if format in ("csv", "both"):
            if self.df is None:
                print("⚠ DataFrame not built yet. Call process_results() first.")
            else:
                csv_path = results_dir / "results_counts.csv"
                # Select relevant columns for CSV
                cols = ["engine", "count_rounds", "count_samples"] + \
                       [k for k in self.keys if k in self.df.columns]
                export_df = self.df[cols].set_index("engine")
                export_df.to_csv(csv_path)
                if verbose:
                    print(f"✓ Exported CSV: {csv_path}")

    def merge_operations(self, verbose: bool = True) -> Path:
        """
        Merge save_operations.json files from all engine subdirectories and write
        operations_summary.json to output_dir.

        When called after load_results(), uses pre-collected data (no second traversal).
        Falls back to a direct walk when called standalone.

        Duplicate keys are allowed only when values are identical across files.
        Any key collision with mismatched values is reported as a warning.

        Returns
        -------
        Path
            Path to the written operations_summary.json file.
        """
        if self._save_ops_collected:
            merged = self._save_ops_merged
            conflicts = self._save_ops_conflicts
            n_files = self._save_ops_n_files
        else:
            # Standalone call before load_results() — walk base_dir directly
            merged = {}
            conflicts = []
            n_files = 0
            for subdir in sorted(self.base_dir.iterdir()):
                if not subdir.is_dir():
                    continue
                ops_file = subdir / "save_operations.json"
                if not ops_file.exists():
                    continue
                with open(ops_file, "r") as f:
                    ops: Dict[str, Any] = json.load(f)
                n_files += 1
                for op_key, op_val in ops.items():
                    if op_key in merged:
                        if merged[op_key] != op_val:
                            conflicts.append(
                                f"  ✗ key '{op_key}' in {subdir.name}: value mismatch"
                            )
                    else:
                        merged[op_key] = op_val

        if conflicts:
            print(f"\n⚠ Conflicts found while merging save_operations:")
            for c in conflicts:
                print(c)

        out_path = self.output_dir / "operations_summary.json"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(merged, f, indent=2)

        if verbose:
            print(f"✓ Merged {n_files} save_operations.json → {out_path}  ({len(merged)} operations)")

        return out_path

    def detect_conflicts(self, verbose: bool = True) -> Path:
        """
        Detect conflicts among operations in operations_summary.json and write
        conflicts_summary.json to output_dir.

        Conflict rules
        --------------
        Case 1 — MODIFY WALL:   same params.ref_wall_id
        Case 2 — MODIFY DOOR:   same params.ref_door_id
        Case 3 — MODIFY STAIR:  same params.ref_stair_id

        Output format
        -------------
        { item_key: [conflicting_item_key, ...] }
        Only items with at least one conflict are included.

        Returns
        -------
        Path
            Path to the written conflicts_summary.json file.
        """
        ops_path = self.output_dir / "operations_summary.json"
        if not ops_path.exists():
            raise FileNotFoundError(f"operations_summary.json not found at {ops_path}. Run merge_operations() first.")

        with open(ops_path, "r") as f:
            ops: Dict[str, Any] = json.load(f)

        # Conflict rules: category -> param key used as group discriminator
        # STAIR has no discriminator — all MODIFY STAIR ops conflict with each other
        CONFLICT_RULES: Dict[str, Any] = {
            "WALL":  "ref_wall_id",
            "DOOR":  "ref_door_id",
            "STAIR": "ref_stair_id",
        }

        # Step 1 — filter MODIFY, then sub-group by category and discriminator
        groups: Dict[str, list] = {}   # "<category>:<discriminator_value>" -> [keys]

        for key, item in ops.items():
            if item.get("change_operation") != "MODIFY":
                continue
            cat = item.get("component_category")
            if cat not in CONFLICT_RULES:
                continue

            discriminator_field = CONFLICT_RULES[cat]
            ref = item.get("params", {}).get(discriminator_field)
            if ref is None:
                continue
            group_key = f"{cat}:{ref}"

            groups.setdefault(group_key, []).append(key)

        # Step 2 — register all-pairs conflicts within each group
        conflicts: Dict[str, list] = {}

        for group in groups.values():
            if len(group) > 1:
                for i, key in enumerate(group):
                    conflicts[key] = group[:i] + group[i + 1:]

        out_path = self.output_dir / "conflicts_summary.json"
        with open(out_path, "w") as f:
            json.dump(conflicts, f, indent=2)

        n_items = len(conflicts)
        n_links = sum(len(v) for v in conflicts.values())

        if verbose:
            print(f"✓ Conflicts detected → {out_path}  ({n_items} items, {n_links} conflict links)")

        return out_path, n_items, n_links

    def plot_samples_comparison(self) -> None:
        """
        Generate and save 4 separate figures comparing count_samples across
        configuration dimensions. Figures are saved to <output_dir>/../figures/.
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self.df

        def _save(fig, name):
            path = figures_dir / name
            fig.savefig(path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            print(f"  ✓ figure   →  figures/{name}")

        # ── 1. By _need ───────────────────────────────────────────────
        if "_need" in df.columns:
            need_vals = sorted(df["_need"].unique())
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.boxplot([df[df["_need"] == v]["count_samples"].values for v in need_vals], labels=need_vals)
            ax.set_xlabel("_need"); ax.set_ylabel("count_samples")
            ax.set_title("count_samples by Need Level"); ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout(); _save(fig, "fig_need.png")

        # ── 2. By IBC ─────────────────────────────────────────────────
        if "IBC" in df.columns:
            ibc_vals = sorted(df["IBC"].unique())
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.boxplot([df[df["IBC"] == v]["count_samples"].values for v in ibc_vals], labels=ibc_vals)
            ax.set_xlabel("IBC"); ax.set_ylabel("count_samples")
            ax.set_title("count_samples by IBC"); ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout(); _save(fig, "fig_ibc.png")

        # ── 3. By ablation combo ──────────────────────────────────────
        if "_ablationplan" in df.columns and "_ablationadjust" in df.columns:
            labels, groups = [], []
            for ap in sorted(df["_ablationplan"].unique()):
                for aa in sorted(df["_ablationadjust"].unique()):
                    mask = (df["_ablationplan"] == ap) & (df["_ablationadjust"] == aa)
                    labels.append(f"plan={ap}\nadj={aa}")
                    groups.append(df[mask]["count_samples"].values)
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.boxplot(groups, labels=labels)
            ax.set_xlabel("Ablation combo"); ax.set_ylabel("count_samples")
            ax.set_title("count_samples by Ablation Flags"); ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout(); _save(fig, "fig_ablation.png")

        # ── 4. Mean samples by _ini × _adj (grouped bars) ────────────
        if "_ini" in df.columns and "_adj" in df.columns:
            ini_vals = sorted(df["_ini"].unique())
            adj_vals = sorted(df["_adj"].unique())
            x = np.arange(len(ini_vals))
            width = 0.35
            colors = ["#4C72B0", "#DD8452"]
            fig, ax = plt.subplots(figsize=(8, 5))
            for i, adj in enumerate(adj_vals):
                means = [df[(df["_ini"] == ini) & (df["_adj"] == adj)]["count_samples"].mean() for ini in ini_vals]
                ax.bar(x + i * width, means, width, label=f"_adj={adj}", color=colors[i % len(colors)])
            ax.set_xticks(x + width / 2)
            ax.set_xticklabels([f"_ini={v}" for v in ini_vals])
            ax.set_ylabel("Mean count_samples")
            ax.set_title("Mean count_samples by _ini × _adj")
            ax.legend(); ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout(); _save(fig, "fig_ini_adj.png")

    def _build_solutions_df(self) -> pd.DataFrame:
        """
        Build a long-form DataFrame with one row per (engine, issue_instance),
        containing the regulation clause, config keys, and n_solutions.
        """
        parsed_cache = {name: self._parse_subfolder_name(name) for name in self.results}

        rows = []
        for engine, entry in self.results.items():
            cs = entry.get("meta", {}).get("count_solutions", {})
            parsed = parsed_cache.get(engine, {})
            for issue_key, n_solutions in cs.items():
                clause = issue_key.split("-")[0]  # e.g. "1006_2_1"
                row = {"engine": engine, "clause": clause, "n_solutions": n_solutions}
                row.update(parsed)
                rows.append(row)

        df = pd.DataFrame(rows)
        for key in self.keys:
            if key in df.columns:
                df[key] = df[key].fillna(-1).astype(int)
        return df

    def plot_solutions_comparison(self) -> None:
        """
        Generate and save figures comparing n_solutions per regulation clause
        across configurations. Figures saved to <output_dir>/../figures/.

        Produces:
            fig_solutions_per_clause.png  — box plot per clause
            fig_solutions_by_need.png     — mean solutions per clause × _need
            fig_solutions_by_ablation.png — mean solutions per clause × ablation combo
        """
        if not self.results:
            print("⚠ No results loaded — run load_results() first.")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self._build_solutions_df()
        if df.empty:
            print("⚠ No solution data found.")
            return

        clauses = sorted(df["clause"].unique())

        def _save(fig, name):
            path = figures_dir / name
            fig.savefig(path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            print(f"  ✓ figure   →  figures/{name}")

        # ── 1. Box plot: n_solutions distribution per clause ──────────
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.boxplot(
            [df[df["clause"] == c]["n_solutions"].values for c in clauses],
            labels=[c.replace("_", ".") for c in clauses],
        )
        ax.set_xlabel("Regulation Clause")
        ax.set_ylabel("n_solutions")
        ax.set_title("Solutions per Regulation Clause (all configs)")
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        fig.tight_layout()
        _save(fig, "fig_solutions_per_clause.png")

        # ── 2. Mean solutions per clause × _need ──────────────────────
        if "_need" in df.columns:
            need_vals = sorted(df["_need"].unique())
            colors = plt.cm.tab10.colors
            x = np.arange(len(clauses))
            width = 0.8 / len(need_vals)

            fig, ax = plt.subplots(figsize=(12, 5))
            for i, need in enumerate(need_vals):
                sub = df[df["_need"] == need]
                means = [sub[sub["clause"] == c]["n_solutions"].mean() for c in clauses]
                ax.bar(x + i * width, means, width, label=f"_need={need}", color=colors[i % len(colors)])
            ax.set_xticks(x + width * (len(need_vals) - 1) / 2)
            ax.set_xticklabels([c.replace("_", ".") for c in clauses])
            ax.set_ylabel("Mean n_solutions")
            ax.set_title("Mean Solutions per Clause × Need Level")
            ax.legend(ncol=len(need_vals), fontsize=8)
            ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout()
            _save(fig, "fig_solutions_by_need.png")

        # ── 3. Mean solutions per clause × ablation combo ─────────────
        if "_ablationplan" in df.columns and "_ablationadjust" in df.columns:
            combos = [
                (ap, aa)
                for ap in sorted(df["_ablationplan"].unique())
                for aa in sorted(df["_ablationadjust"].unique())
            ]
            colors = ["#4C72B0", "#DD8452", "#55A868", "#C44E52"]
            x = np.arange(len(clauses))
            width = 0.8 / len(combos)

            fig, ax = plt.subplots(figsize=(12, 5))
            for i, (ap, aa) in enumerate(combos):
                sub = df[(df["_ablationplan"] == ap) & (df["_ablationadjust"] == aa)]
                means = [sub[sub["clause"] == c]["n_solutions"].mean() for c in clauses]
                ax.bar(x + i * width, means, width,
                       label=f"plan={ap}, adj={aa}", color=colors[i % len(colors)])
            ax.set_xticks(x + width * (len(combos) - 1) / 2)
            ax.set_xticklabels([c.replace("_", ".") for c in clauses])
            ax.set_ylabel("Mean n_solutions")
            ax.set_title("Mean Solutions per Clause × Ablation Flags")
            ax.legend(fontsize=8)
            ax.grid(axis="y", linestyle="--", alpha=0.4)
            fig.tight_layout()
            _save(fig, "fig_solutions_by_ablation.png")

    def apply_filter(self, filter_keys: list) -> "str | None":
        """
        Filter self.results (and self.df if populated) to entries whose engine
        name contains ALL filter_keys.  Only applies when every key is present
        somewhere in the data.

        Returns the suffix string (joined keys) to append to figure filenames,
        or None if the filter could not be applied (caller should abort).
        """
        if not filter_keys:
            return ""
        engine_names = list(self.results.keys())
        all_present = all(
            any(k in e for e in engine_names)
            for k in filter_keys
        )
        if not all_present:
            print(f"  ⚠ filter   →  skipped (not all filter_keys found in data)")
            return None

        self.results = {
            e: v for e, v in self.results.items()
            if all(k in e for k in filter_keys)
        }
        suffix = "".join(filter_keys)

        if self.df is not None:
            mask = self.df["engine"].apply(lambda e: all(k in e for k in filter_keys))
            self.df = self.df[mask].reset_index(drop=True)
            print(f"  ✓ filter   →  {len(self.df)} rows  (suffix: '{suffix}')")
        else:
            print(f"  ✓ filter   →  {len(self.results)} engines  (suffix: '{suffix}')")

        return suffix

    def plot_res_sampling(self, suffix: str = "") -> None:
        """
        Line plot of Total Sampling Amount across all 7 IBC cases,
        with one line per _need level (1-5).

        X-axis : Compliance Checking Cases  (Case1: IBC1 … Case7: IBC7)
        Y-axis : Total Sampling Amount      (sum of count_samples per cell)
        Lines  : _need = 1 … 5, each with a distinct color + marker
        Saved  : <output_dir>/../figures/fig_res_sampling.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "count_samples"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing for plot_ibc_sampling_lines: {required_cols - set(self.df.columns)}")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self.df
        df_plot = df[(df["IBC"] >= 1) & (df["IBC"] <= 7) & (df["_need"] >= 1) & (df["_need"] <= 5)].copy()

        if df_plot.empty:
            print("⚠ No data after filtering IBC [1–7] and _need [1–5]")
            return

        ibc_vals  = list(range(1, 8))   # 1-7
        need_vals = list(range(1, 6))   # 1-5

        # Compute issue count per IBC from count_solutions (use first available need as representative)
        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc  = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        # Scientific palette — deep/muted colors (tab10-style), white background
        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2"]
        MARKERS = ["o", "s", "^", "D", "v", "P", "X"]

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(16, 8))

            for i, need in enumerate(need_vals):
                sub = df_plot[df_plot["_need"] == need]
                totals = [
                    sub[sub["IBC"] == ibc]["count_samples"].sum()
                    for ibc in ibc_vals
                ]
                ax.plot(
                    ibc_vals,
                    totals,
                    color=COLORS[i],
                    marker=MARKERS[i],
                    linewidth=1.8,
                    markersize=7,
                    label=rf"$i_{{\mathrm{{inter}}}}$ = {need}",
                )
                for ibc, val in zip(ibc_vals, totals):
                    ax.annotate(
                        f"{int(val)}",
                        xy=(ibc, val),
                        xytext=(0, 7),
                        textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=9, color=COLORS[i],
                    )

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Total Sampling Amount", fontsize=15)
            ax.tick_params(axis="y", labelsize=13)
            ax.legend(fontsize=13, framealpha=0.5)
            ax.grid(linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_sampling{suffix}.png"
            path = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_sampling{suffix}.png")

    def plot_average(self, suffix: str = "") -> None:
        """
        Line plot of mean Total Sampling Amount across all 7 IBC cases,
        averaged over random seeds, with one line per _need level (1-5).

        Seeds are first averaged per (IBC, _need) cell; the shaded band
        shows ±1 std across seeds.

        X-axis : Compliance Checking Cases  (Case1: IBC1 … Case7: IBC7)
        Y-axis : Mean Total Sampling Amount (averaged over seeds)
        Lines  : _need = 1 … 5
        Saved  : <output_dir>/../figures/fig_res_average.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "_seed", "count_samples"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self.df
        df_plot = df[
            (df["IBC"] >= 1) & (df["IBC"] <= 7) &
            (df["_need"] >= 1) & (df["_need"] <= 5)
        ].copy()

        if df_plot.empty:
            print("⚠ No data after filtering IBC [1–7] and _need [1–5]")
            return

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        # Average count_samples per seed first, then across seeds
        # Group: (IBC, _need, _seed) → sum samples, then average over _seed
        per_seed = (
            df_plot
            .groupby(["IBC", "_need", "_seed"])["count_samples"]
            .sum()
            .reset_index()
        )

        # Collect zero entries for end-of-run report
        zero_rows = per_seed[per_seed["count_samples"] == 0]

        agg = (
            per_seed
            .groupby(["IBC", "_need"])["count_samples"]
            .agg(mean="mean", std="std")
            .reset_index()
        )
        agg["std"] = agg["std"].fillna(0)

        # Issue counts from results (same logic as plot_res_sampling)
        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2"]
        MARKERS = ["o", "s", "^", "D", "v", "P", "X"]

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(16, 8))

            for i, need in enumerate(need_vals):
                sub = agg[agg["_need"] == need]
                means = [
                    sub[sub["IBC"] == ibc]["mean"].values[0]
                    if not sub[sub["IBC"] == ibc].empty else 0
                    for ibc in ibc_vals
                ]
                stds = [
                    sub[sub["IBC"] == ibc]["std"].values[0]
                    if not sub[sub["IBC"] == ibc].empty else 0
                    for ibc in ibc_vals
                ]

                means = np.array(means, dtype=float)
                stds  = np.array(stds,  dtype=float)

                ax.plot(
                    ibc_vals, means,
                    color=COLORS[i], marker=MARKERS[i],
                    linewidth=1.8, markersize=7,
                    label=rf"$i_{{\mathrm{{inter}}}}$ = {need}",
                )
                ax.fill_between(
                    ibc_vals,
                    means - stds, means + stds,
                    color=COLORS[i], alpha=0.12,
                )
                for ibc, m, s in zip(ibc_vals, means, stds):
                    ax.annotate(
                        f"{m:.1f}",
                        xy=(ibc, m),
                        xytext=(0, 7),
                        textcoords="offset points",
                        ha="center", va="bottom",
                        fontsize=9, color=COLORS[i],
                    )

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Mean Total Sampling Amount (avg over seeds)", fontsize=15)
            ax.set_ylim(0, 300)
            ax.tick_params(axis="y", labelsize=13)
            ax.legend(fontsize=13, framealpha=0.5)
            ax.grid(linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_average{suffix}.png"
            path = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_average{suffix}.png")

        if not zero_rows.empty:
            print(f"  ⚠ zero count_samples ({len(zero_rows)} entries):")
            for _, row in zero_rows.iterrows():
                print(f"      IBC={int(row['IBC'])}  _need={int(row['_need'])}  _seed={int(row['_seed'])}")

    def plot_average_box(self, suffix: str = "") -> None:
        """
        Grouped box plot of Total Sampling Amount across all 7 IBC cases.

        Each IBC position holds one box per _need level (1-5); each box
        shows the distribution across 10 random seeds.

        X-axis : Compliance Checking Cases (Case1: IBC1 … Case7: IBC7)
        Y-axis : Total Sampling Amount per seed
        Boxes  : _need = 1 … 5, grouped within each IBC position
        Saved  : <output_dir>/../figures/fig_res_average_box.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "_seed", "count_samples"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self.df
        df_plot = df[
            (df["IBC"] >= 1) & (df["IBC"] <= 7) &
            (df["_need"] >= 1) & (df["_need"] <= 5)
        ].copy()

        if df_plot.empty:
            print("⚠ No data after filtering IBC [1–7] and _need [1–5]")
            return

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        # Sum samples per (IBC, _need, _seed) — one value per seed
        per_seed = (
            df_plot
            .groupby(["IBC", "_need", "_seed"])["count_samples"]
            .sum()
            .reset_index()
        )

        # Report zeros
        zero_rows = per_seed[per_seed["count_samples"] == 0]

        # Issue counts
        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]
        n_need  = len(need_vals)
        width   = 0.8 / n_need          # box width
        offsets = np.linspace(-(n_need - 1) / 2, (n_need - 1) / 2, n_need) * width

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(16, 8))

            for i, need in enumerate(need_vals):
                sub = per_seed[per_seed["_need"] == need]
                positions = [ibc + offsets[i] for ibc in ibc_vals]
                data = [
                    sub[sub["IBC"] == ibc]["count_samples"].values
                    for ibc in ibc_vals
                ]
                bp = ax.boxplot(
                    data,
                    positions=positions,
                    widths=width * 0.9,
                    patch_artist=True,
                    boxprops=dict(facecolor=COLORS[i], alpha=0.55),
                    medianprops=dict(color=COLORS[i], linewidth=2),
                    whiskerprops=dict(color=COLORS[i], linewidth=1.2),
                    capprops=dict(color=COLORS[i], linewidth=1.2),
                    flierprops=dict(marker="o", color=COLORS[i], markersize=4, alpha=0.5),
                    manage_ticks=False,
                )
                # Legend proxy
                ax.plot([], [], color=COLORS[i], linewidth=4, alpha=0.55,
                        label=rf"$i_{{\mathrm{{inter}}}}$ = {need}")

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Total Sampling Amount (per seed)", fontsize=15)
            ax.set_ylim(0, 300)
            ax.tick_params(axis="y", labelsize=13)
            ax.legend(fontsize=13, framealpha=0.5)
            ax.grid(axis="y", linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_average_box{suffix}.png"
            path = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_average_box{suffix}.png")

        if not zero_rows.empty:
            print(f"  ⚠ zero count_samples ({len(zero_rows)} entries):")
            for _, row in zero_rows.iterrows():
                print(f"      IBC={int(row['IBC'])}  _need={int(row['_need'])}  _seed={int(row['_seed'])}")

    def plot_average_combined(self, suffix: str = "") -> None:
        """
        Combined figure: left panel = mean ± std line plot, right panel = grouped box plot.
        Both share the same y-axis range [0, 300].
        Saved : <output_dir>/../figures/fig_res_average_combined{suffix}.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "_seed", "count_samples"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        df = self.df
        df_plot = df[
            (df["IBC"] >= 1) & (df["IBC"] <= 7) &
            (df["_need"] >= 1) & (df["_need"] <= 5)
        ].copy()

        if df_plot.empty:
            print("⚠ No data after filtering IBC [1–7] and _need [1–5]")
            return

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        per_seed = (
            df_plot
            .groupby(["IBC", "_need", "_seed"])["count_samples"]
            .sum()
            .reset_index()
        )
        zero_rows = per_seed[per_seed["count_samples"] == 0]

        agg = (
            per_seed
            .groupby(["IBC", "_need"])["count_samples"]
            .agg(mean="mean", std="std")
            .reset_index()
        )
        agg["std"] = agg["std"].fillna(0)

        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]
        MARKERS = ["o", "s", "^", "D", "v"]
        n_need  = len(need_vals)
        width   = 0.8 / n_need
        offsets = np.linspace(-(n_need - 1) / 2, (n_need - 1) / 2, n_need) * width

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, (ax_line, ax_box) = plt.subplots(1, 2, figsize=(28, 8), sharey=True)

            # ── Left: mean ± std line ────────────────────────────────
            for i, need in enumerate(need_vals):
                sub = agg[agg["_need"] == need]
                means = np.array([
                    sub[sub["IBC"] == ibc]["mean"].values[0]
                    if not sub[sub["IBC"] == ibc].empty else 0
                    for ibc in ibc_vals
                ], dtype=float)
                stds = np.array([
                    sub[sub["IBC"] == ibc]["std"].values[0]
                    if not sub[sub["IBC"] == ibc].empty else 0
                    for ibc in ibc_vals
                ], dtype=float)

                ax_line.plot(
                    ibc_vals, means,
                    color=COLORS[i], marker=MARKERS[i],
                    linewidth=1.8, markersize=7,
                    label=rf"$i_{{\mathrm{{inter}}}}$ = {need}",
                )
                ax_line.fill_between(ibc_vals, means - stds, means + stds,
                                     color=COLORS[i], alpha=0.12)
                for ibc, m in zip(ibc_vals, means):
                    ax_line.annotate(
                        f"{m:.1f}", xy=(ibc, m), xytext=(0, 7),
                        textcoords="offset points",
                        ha="center", va="bottom", fontsize=9, color=COLORS[i],
                    )

            ax_line.set_xticks(ibc_vals)
            ax_line.set_xticklabels(x_labels, fontsize=13)
            ax_line.set_ylabel("Total Sampling Amount", fontsize=15)
            ax_line.set_ylim(0, 300)
            ax_line.tick_params(axis="y", labelsize=13)
            ax_line.legend(fontsize=13, framealpha=0.5)
            ax_line.grid(linestyle="--", alpha=0.4)
            ax_line.set_title("Mean ± Std (across seeds)", fontsize=14)

            # ── Right: grouped box ───────────────────────────────────
            for i, need in enumerate(need_vals):
                sub = per_seed[per_seed["_need"] == need]
                positions = [ibc + offsets[i] for ibc in ibc_vals]
                data = [sub[sub["IBC"] == ibc]["count_samples"].values for ibc in ibc_vals]
                ax_box.boxplot(
                    data,
                    positions=positions,
                    widths=width * 0.9,
                    patch_artist=True,
                    boxprops=dict(facecolor=COLORS[i], alpha=0.55),
                    medianprops=dict(color=COLORS[i], linewidth=2),
                    whiskerprops=dict(color=COLORS[i], linewidth=1.2),
                    capprops=dict(color=COLORS[i], linewidth=1.2),
                    flierprops=dict(marker="o", color=COLORS[i], markersize=4, alpha=0.5),
                    manage_ticks=False,
                )
                ax_box.plot([], [], color=COLORS[i], linewidth=4, alpha=0.55,
                            label=rf"$i_{{\mathrm{{inter}}}}$ = {need}")

            ax_box.set_xticks(ibc_vals)
            ax_box.set_xticklabels(x_labels, fontsize=13)
            ax_box.set_ylim(0, 300)
            ax_box.tick_params(axis="y", labelsize=13)
            ax_box.legend(fontsize=13, framealpha=0.5)
            ax_box.grid(axis="y", linestyle="--", alpha=0.4)
            ax_box.set_title("Distribution per seed", fontsize=14)

            fig.tight_layout()
            fname = f"fig_res_average_combined{suffix}.png"
            path = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_average_combined{suffix}.png")

        if not zero_rows.empty:
            print(f"  ⚠ zero count_samples ({len(zero_rows)} entries):")
            for _, row in zero_rows.iterrows():
                print(f"      IBC={int(row['IBC'])}  _need={int(row['_need'])}  _seed={int(row['_seed'])}")

    def plot_average_ablation_line(
        self,
        filter_keys_solid: list,
        filter_keys_dashed: list,
        suffix: str = "",
    ) -> None:
        """
        Overlay two seed-averaged line groups (solid vs dashed), mirroring
        plot_res_sampling_ablation but averaging over seeds first.

        Solid lines   : rows matching filter_keys_solid
        Dashed lines  : rows matching filter_keys_dashed
        Shaded band   : ±1 std across seeds (per group)
        Saved : figures/fig_res_average_ablation_line{suffix}.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "_seed", "count_samples", "engine"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        def _filter(df, keys):
            mask = df["engine"].apply(lambda e: all(k in e for k in keys))
            return df[mask].copy()

        def _agg(df):
            per_seed = (
                df.groupby(["IBC", "_need", "_seed"])["count_samples"]
                .sum().reset_index()
            )
            agg = (
                per_seed.groupby(["IBC", "_need"])["count_samples"]
                .agg(mean="mean", std="std").reset_index()
            )
            agg["std"] = agg["std"].fillna(0)
            return per_seed, agg

        df_solid  = _filter(self.df, filter_keys_solid)
        df_dashed = _filter(self.df, filter_keys_dashed)

        if df_solid.empty or df_dashed.empty:
            print(f"⚠ Empty filter result — skipping {suffix}")
            return

        df_solid  = df_solid[(df_solid["IBC"] >= 1) & (df_solid["IBC"] <= 7) & (df_solid["_need"] >= 1) & (df_solid["_need"] <= 5)]
        df_dashed = df_dashed[(df_dashed["IBC"] >= 1) & (df_dashed["IBC"] <= 7) & (df_dashed["_need"] >= 1) & (df_dashed["_need"] <= 5)]

        ps_solid,  agg_solid  = _agg(df_solid)
        ps_dashed, agg_dashed = _agg(df_dashed)

        zero_rows = pd.concat([
            ps_solid[ps_solid["count_samples"] == 0],
            ps_dashed[ps_dashed["count_samples"] == 0],
        ])

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]
        MARKERS = ["o", "s", "^", "D", "v"]

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(10, 8))

            for i, need in enumerate(need_vals):
                color  = COLORS[i]
                marker = MARKERS[i]

                for agg, ls, mfc, alpha_band, ann_offset in (
                    (agg_solid,  "-",  color,  0.15, ( 0, -10)),
                    (agg_dashed, (0, (3, 0.5)), "none", 0.08, ( 0,  7)),
                ):
                    sub   = agg[agg["_need"] == need]
                    means = np.array([
                        sub[sub["IBC"] == ibc]["mean"].values[0]
                        if not sub[sub["IBC"] == ibc].empty else 0
                        for ibc in ibc_vals
                    ], dtype=float)
                    stds = np.array([
                        sub[sub["IBC"] == ibc]["std"].values[0]
                        if not sub[sub["IBC"] == ibc].empty else 0
                        for ibc in ibc_vals
                    ], dtype=float)

                    ax.plot(ibc_vals, means,
                            color=color, linestyle=ls,
                            marker=marker, markerfacecolor=mfc,
                            linewidth=1.8, markersize=7)
                    ax.fill_between(ibc_vals, means - stds, means + stds,
                                    color=color, alpha=alpha_band)
                    va = "bottom" if ann_offset[1] > 0 else "top"
                    for ibc, m in zip(ibc_vals, means):
                        ax.annotate(
                            f"{m:.1f}", xy=(ibc, m), xytext=ann_offset,
                            textcoords="offset points",
                            ha="center", va=va, fontsize=8, color=color,
                        )

            # Legend (same 2-column style as plot_res_sampling_ablation)
            from matplotlib.lines import Line2D
            from matplotlib.patches import Patch
            col_solid  = Patch(facecolor="none", edgecolor="none", label="w/")
            col_dashed = Patch(facecolor="none", edgecolor="none", label="w/o  adjustment")
            solid_h  = [col_solid]
            dashed_h = [col_dashed]
            for j, need in enumerate(need_vals):
                c = COLORS[j]; m = MARKERS[j]; lbl = rf"$i_{{\mathrm{{inter}}}}$ = {need}"
                solid_h.append(Line2D([0], [0], color=c, linestyle="-",  marker=m,
                                      markerfacecolor=c,      linewidth=1.8, markersize=7, label=lbl))
                dashed_h.append(Line2D([0], [0], color=c, linestyle="--", marker=m,
                                       markerfacecolor="none", linewidth=1.8, markersize=7, label=lbl))
            ax.legend(handles=solid_h + dashed_h, ncols=2, fontsize=13,
                      framealpha=0.5, loc="upper left")

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Total Sampling Amount (Average)", fontsize=15)
            ax.set_ylim(0, 250)
            ax.tick_params(axis="y", labelsize=13)
            ax.grid(linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_average_ablation_line{suffix}.png"
            fig.savefig(figures_dir / fname, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_average_ablation_line{suffix}.png")

        if not zero_rows.empty:
            print(f"  ⚠ zero count_samples ({len(zero_rows)} entries):")
            for _, row in zero_rows.iterrows():
                print(f"      IBC={int(row['IBC'])}  _need={int(row['_need'])}  _seed={int(row['_seed'])}")

    def plot_average_ablation_box(
        self,
        filter_keys_solid: list,
        filter_keys_dashed: list,
        suffix: str = "",
    ) -> None:
        """
        Grouped box plot comparing two ablation groups side by side.

        Solid-fill boxes  : rows matching filter_keys_solid
        Hatched boxes     : rows matching filter_keys_dashed
        Within each IBC position, solid group and dashed group are interleaved
        per _need level.
        Saved : figures/fig_res_average_ablation_box{suffix}.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "_seed", "count_samples", "engine"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        def _filter(df, keys):
            mask = df["engine"].apply(lambda e: all(k in e for k in keys))
            return df[mask].copy()

        def _per_seed(df):
            return (
                df.groupby(["IBC", "_need", "_seed"])["count_samples"]
                .sum().reset_index()
            )

        df_solid  = _filter(self.df, filter_keys_solid)
        df_dashed = _filter(self.df, filter_keys_dashed)

        if df_solid.empty or df_dashed.empty:
            print(f"⚠ Empty filter result — skipping {suffix}")
            return

        df_solid  = df_solid[(df_solid["IBC"] >= 1) & (df_solid["IBC"] <= 7) & (df_solid["_need"] >= 1) & (df_solid["_need"] <= 5)]
        df_dashed = df_dashed[(df_dashed["IBC"] >= 1) & (df_dashed["IBC"] <= 7) & (df_dashed["_need"] >= 1) & (df_dashed["_need"] <= 5)]

        ps_solid  = _per_seed(df_solid)
        ps_dashed = _per_seed(df_dashed)

        zero_rows = pd.concat([
            ps_solid[ps_solid["count_samples"] == 0],
            ps_dashed[ps_dashed["count_samples"] == 0],
        ])

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]
        n_need  = len(need_vals)
        # Each IBC slot: n_need pairs (solid+dashed), with a small gap between pairs
        pair_width = 0.8 / n_need
        box_width  = pair_width * 0.42
        # solid offset: left of pair centre; dashed offset: right of pair centre
        pair_centres = np.linspace(-(n_need - 1) / 2, (n_need - 1) / 2, n_need) * pair_width

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(12, 5))

            for i, need in enumerate(need_vals):
                color = COLORS[i]
                for ps, offset, hatch, alpha, lbl_suffix in (
                    (ps_solid,  -box_width * 0.55, "",     0.55, "w/"),
                    (ps_dashed,  box_width * 0.55, "///",  0.35, "w/o"),
                ):
                    positions = [ibc + pair_centres[i] + offset for ibc in ibc_vals]
                    data = [ps[(ps["IBC"] == ibc) & (ps["_need"] == need)]["count_samples"].values
                            for ibc in ibc_vals]
                    ax.boxplot(
                        data,
                        positions=positions,
                        widths=box_width,
                        patch_artist=True,
                        boxprops=dict(facecolor=color, alpha=alpha, hatch=hatch),
                        medianprops=dict(color=color, linewidth=2),
                        whiskerprops=dict(color=color, linewidth=1.2),
                        capprops=dict(color=color, linewidth=1.2),
                        flierprops=dict(marker="o", color=color, markersize=3, alpha=0.5),
                        manage_ticks=False,
                    )

            # Legend: color = _need, hatch = group
            from matplotlib.patches import Patch
            need_handles = [
                Patch(facecolor=COLORS[j], alpha=0.55,
                      label=rf"$i_{{\mathrm{{inter}}}}$ = {need}")
                for j, need in enumerate(need_vals)
            ]
            group_handles = [
                Patch(facecolor="grey", alpha=0.55, hatch="",    label="w/"),
                Patch(facecolor="grey", alpha=0.35, hatch="///", label="w/o  adjustment"),
            ]
            ax.legend(handles=need_handles + group_handles, fontsize=12,
                      framealpha=0.5, loc="upper left")

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Total Sampling Amount (Average)", fontsize=15)
            ax.set_ylim(0, 250)
            ax.tick_params(axis="y", labelsize=13)
            ax.grid(axis="y", linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_average_ablation_box{suffix}.png"
            fig.savefig(figures_dir / fname, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_average_ablation_box{suffix}.png")

        if not zero_rows.empty:
            print(f"  ⚠ zero count_samples ({len(zero_rows)} entries):")
            for _, row in zero_rows.iterrows():
                print(f"      IBC={int(row['IBC'])}  _need={int(row['_need'])}  _seed={int(row['_seed'])}")

    def plot_res_sampling_ablation(
        self,
        filter_keys_solid: list,
        filter_keys_dashed: list,
        suffix: str = "",
    ) -> None:
        """
        Overlay two ablation groups in one sampling plot.

        Solid lines   : rows matching filter_keys_solid  (e.g. _ablationadjust0)
        Dashed lines  : rows matching filter_keys_dashed (e.g. _ablationadjust1)

        Same color per _need level across both groups.
        Legend: color proxy for _need, linestyle proxy for group.
        Saved : <output_dir>/../figures/fig_res_sampling_ablation{suffix}.png
        """
        if self.df is None or self.df.empty:
            print("⚠ No processed data — run process_results() first.")
            return

        required_cols = {"IBC", "_need", "count_samples", "engine"}
        if not required_cols.issubset(self.df.columns):
            print(f"⚠ Required columns missing: {required_cols - set(self.df.columns)}")
            return

        def _filter(df, keys):
            if not keys:
                return df
            mask = df["engine"].apply(lambda e: all(k in e for k in keys))
            return df[mask].copy()

        df_solid  = _filter(self.df, filter_keys_solid)
        df_dashed = _filter(self.df, filter_keys_dashed)

        if df_solid.empty:
            print(f"⚠ No rows matched filter_keys_solid: {filter_keys_solid}")
            return
        if df_dashed.empty:
            print(f"⚠ No rows matched filter_keys_dashed: {filter_keys_dashed}")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        # Reuse issue_count logic from plot_res_sampling
        issue_count: dict[int, int] = {}
        if self.results:
            for engine_name, entry in self.results.items():
                parsed = self._parse_subfolder_name(engine_name)
                ibc = parsed.get("IBC")
                if ibc not in ibc_vals or ibc in issue_count:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if count_solutions:
                    issue_count[ibc] = len(count_solutions)

        COLORS  = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]
        MARKERS = ["o", "s", "^", "D", "v"]

        x_labels = [
            f"Case {i}\n({issue_count[i]} issues)" if i in issue_count else f"Case {i}"
            for i in ibc_vals
        ]

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(16, 8))

            for i, need in enumerate(need_vals):
                color  = COLORS[i]
                marker = MARKERS[i]
                label  = rf"$i_{{\mathrm{{inter}}}}$ = {need}"

                for df_grp, ls, mfc in (
                    (df_solid,  "-",  color),   # solid, filled marker
                    (df_dashed, "--", "none"),   # dashed, hollow marker
                ):
                    sub = df_grp[(df_grp["IBC"] >= 1) & (df_grp["IBC"] <= 7) & (df_grp["_need"] == need)]
                    totals = [sub[sub["IBC"] == ibc]["count_samples"].sum() for ibc in ibc_vals]
                    ax.plot(
                        ibc_vals, totals,
                        color=color, linestyle=ls,
                        marker=marker, markerfacecolor=mfc,
                        linewidth=1.8, markersize=7,
                    )
                    # solid → bottom-left of marker; dashed → top-right of marker
                    if ls == "-":
                        ann_xy, ann_ha, ann_va = (-7, -7), "right", "top"
                    else:
                        ann_xy, ann_ha, ann_va = (7,  7),  "left",  "bottom"
                    for ibc, val in zip(ibc_vals, totals):
                        ax.annotate(
                            f"{int(val)}",
                            xy=(ibc, val),
                            xytext=ann_xy,
                            textcoords="offset points",
                            ha=ann_ha, va=ann_va,
                            fontsize=9, color=color,
                        )

            # Single 2-column legend (matplotlib fills column-first: top→bottom, then next col).
            # Build col 1 (solid) then col 2 (dashed) so they land in the right columns.
            from matplotlib.lines import Line2D
            from matplotlib.patches import Patch

            col_title_solid  = Patch(facecolor="none", edgecolor="none",
                                     label="w/")
            col_title_dashed = Patch(facecolor="none", edgecolor="none",
                                     label="w/o  adjustment mechanism")

            solid_handles  = [col_title_solid]
            dashed_handles = [col_title_dashed]
            for j, need in enumerate(need_vals):
                c = COLORS[j]; m = MARKERS[j]
                lbl = rf"$i_{{\mathrm{{inter}}}}$ = {need}"
                solid_handles.append(
                    Line2D([0], [0], color=c, linestyle="-",  marker=m,
                           markerfacecolor=c,      linewidth=1.8, markersize=7, label=lbl)
                )
                dashed_handles.append(
                    Line2D([0], [0], color=c, linestyle="--", marker=m,
                           markerfacecolor="none", linewidth=1.8, markersize=7, label=lbl)
                )
            ax.legend(handles=solid_handles + dashed_handles, ncols=2, fontsize=13,
                      framealpha=0.5, loc="upper left")

            ax.set_xticks(ibc_vals)
            ax.set_xticklabels(x_labels, fontsize=13)
            ax.set_ylabel("Total Sampling Amount", fontsize=15)
            ax.tick_params(axis="y", labelsize=13)
            ax.grid(linestyle="--", alpha=0.4)

            fig.tight_layout()
            fname = f"fig_res_sampling_ablation{suffix}.png"
            path  = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_sampling_ablation{suffix}.png")

    def plot_res_threshold_sufficiency(
        self,
        suffix: str = "",
        exclude_1204: bool = False) -> None:
        """
        7×5 heatmap showing what fraction of issues in each (IBC, need)
        configuration have n_solutions >= need (the sufficiency threshold).

        Rows   : Compliance Checking Cases  (Case 1 … Case 7)
        Cols   : Need Level                 (Need 1 … Need 5)
        Cell   : % of issues where n_solutions >= need
        Color  : RdYlGn  (red = 0%, green = 100%)
        Saved  : <output_dir>/../figures/fig_res_threshold_sufficiency.png

        Parameters
        ----------
        exclude_1204 : bool, default=False
            If True, issue keys starting with '1204' are excluded from the
            total and met counts.
        """
        if not self.results:
            print("⚠ No results loaded — run load_results() first.")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))
        cell_vals: dict[tuple, list] = {}   # (ibc, need) → [pct per seed]

        for engine_name, entry in self.results.items():
            parsed = self._parse_subfolder_name(engine_name)
            ibc  = parsed.get("IBC")
            need = parsed.get("_need")
            if ibc not in ibc_vals or need not in need_vals:
                continue
            count_solutions = entry.get("meta", {}).get("count_solutions", {})
            if not count_solutions:
                continue
            if exclude_1204:
                count_solutions = {k: v for k, v in count_solutions.items() if not k.startswith("1204")}
            if not count_solutions:
                continue
            total = len(count_solutions)
            met   = sum(1 for v in count_solutions.values() if v >= need)
            cell_vals.setdefault((ibc, need), []).append(met / total * 100)

        matrix = np.full((7, 5), np.nan)
        for (ibc, need), vals in cell_vals.items():
            matrix[ibc - 1, need - 1] = np.mean(vals)

        # Transpose so x=IBC (Cases), y=need (i_inter); flip so need=1 is at bottom
        display = np.flipud(matrix.T)   # shape (5_need, 7_IBC), row 0 = need 5

        with plt.style.context("default"):
            fig, ax = plt.subplots(figsize=(12, 6))
            fig.subplots_adjust(right=0.82)

            im = ax.imshow(display, cmap="RdYlGn", vmin=0, vmax=100, aspect="auto")

            for r in range(5):        # r = visual row (0=top=need5 … 4=bottom=need1)
                for c in range(7):    # c = IBC index
                    val = matrix[c, 4 - r]   # 4-r maps visual row back to need index
                    if np.isnan(val):
                        continue
                    text_color = "white" if val <= 25 else "black"
                    ax.text(c, r, f"{val:.0f}%", ha="center", va="center",
                            fontsize=9, color=text_color, fontweight="bold")

            ax.set_xticks(range(7))
            ax.set_xticklabels([f"Case {i}" for i in ibc_vals], fontsize=13)
            ax.set_yticks(range(5))
            ax.set_yticklabels([str(n) for n in reversed(need_vals)], fontsize=13)
            ax.set_ylabel(r"Intervention Threshold $i_{\mathrm{inter}}$", fontsize=15)

            cax  = fig.add_axes([0.85, 0.15, 0.02, 0.7])
            cbar = fig.colorbar(im, cax=cax)
            cbar.set_label(
                r"Compliance Issues reaching at least $i_{\mathrm{inter}}$ solutions (%)", fontsize=13
            )
            cbar.ax.tick_params(labelsize=11)
            excl_tag = "_no1204" if exclude_1204 else "_all"
            fname = f"fig_res_threshold_sufficiency{excl_tag}{suffix}.png"
            path = figures_dir / fname
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_res_threshold_sufficiency{excl_tag}{suffix}.png")

    def plot_sufficiency_ablation(
        self,
        filter_keys_solid: list,
        filter_keys_dashed: list,
        suffix: str = "",
        exclude_1204: bool = False,
        top_n: int = None,
    ) -> None:
        """
        Side-by-side heatmaps comparing two ablation groups, with sufficiency
        values averaged across random seeds.

        Left  : rows matching filter_keys_solid  (w/ adjustment)
        Right : rows matching filter_keys_dashed (w/o adjustment)

        Each cell = mean % of issues reaching >= need solutions, averaged over seeds.
        If top_n is set, only the highest top_n seed values are averaged.
        Saved : figures/fig_sufficiency_ablation{excl_tag}{suffix}.png
        """
        if not self.results:
            print("⚠ No results loaded — run load_results() first.")
            return

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        def _build_matrix(filter_keys):
            # Accumulate per-seed percentages per (IBC, need), then average
            cell_vals: dict[tuple, list] = {}
            for engine_name, entry in self.results.items():
                if not all(k in engine_name for k in filter_keys):
                    continue
                parsed = self._parse_subfolder_name(engine_name)
                ibc  = parsed.get("IBC")
                need = parsed.get("_need")
                if ibc not in ibc_vals or need not in need_vals:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if not count_solutions:
                    continue
                if exclude_1204:
                    count_solutions = {k: v for k, v in count_solutions.items() if not k.startswith("1204")}
                if not count_solutions:
                    continue
                total = len(count_solutions)
                met   = sum(1 for v in count_solutions.values() if v >= need)
                cell_vals.setdefault((ibc, need), []).append(met / total * 100)

            matrix = np.full((7, 5), np.nan)
            for (ibc, need), vals in cell_vals.items():
                selected = sorted(vals)[-top_n:] if top_n is not None else vals
                matrix[ibc - 1, need - 1] = np.mean(selected)
            return matrix

        mat_solid  = _build_matrix(filter_keys_solid)
        mat_dashed = _build_matrix(filter_keys_dashed)

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        top_tag = f"_top{top_n}" if top_n is not None else ""

        cmap = plt.get_cmap("RdYlGn").copy()
        cmap.set_bad("lightgray")

        titles = ["w/ adjustment", "w/o adjustment"]
        matrices = [mat_solid, mat_dashed]

        with plt.style.context("default"):
            fig, axes = plt.subplots(1, 2, figsize=(18, 5), sharey=True)
            fig.subplots_adjust(right=0.85, wspace=0.04)

            for ax, matrix, title in zip(axes, matrices, titles):
                display = np.flipud(matrix.T)   # shape (5_need, 7_IBC)
                im = ax.imshow(display, cmap=cmap, vmin=0, vmax=100, aspect="auto")

                for r in range(5):
                    for c in range(7):
                        val = matrix[c, 4 - r]
                        if np.isnan(val):
                            continue
                        text_color = "white" if val <= 25 else "black"
                        ax.text(c, r, f"{val:.0f}%", ha="center", va="center",
                                fontsize=9, color=text_color, fontweight="bold")

                ax.set_xticks(range(7))
                ax.set_xticklabels([f"Case {i}" for i in ibc_vals], fontsize=12)
                ax.set_yticks(range(5))
                ax.set_yticklabels([str(n) for n in reversed(need_vals)], fontsize=12)
                ax.set_title(title, fontsize=13)

            axes[0].set_ylabel(r"Intervention Threshold $i_{\mathrm{inter}}$", fontsize=14)

            # Shared colorbar pinned to the far right
            cax  = fig.add_axes([0.87, 0.15, 0.015, 0.7])
            cbar = fig.colorbar(im, cax=cax)
            cbar.set_label(
                r"Issues reaching at least $i_{\mathrm{inter}}$ solutions (%, avg)",
                fontsize=12,
            )
            cbar.ax.tick_params(labelsize=11)
            excl_tag = "_no1204" if exclude_1204 else "_all"
            fname = f"fig_sufficiency_ablation{excl_tag}{top_tag}{suffix}.png"
            fig.savefig(figures_dir / fname, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/{fname}")

    def plot_sufficiency_ablation_not100(
        self,
        filter_keys_solid: list,
        filter_keys_dashed: list,
        suffix: str = "",
        exclude_1204: bool = False,
    ) -> None:
        """
        Same x/y structure as plot_sufficiency_ablation, but each cell shows
        how many seeds (out of all seeds) did NOT achieve 100% sufficiency
        for that (IBC, need) combination.

        Cell value = count of seeds where (met / total) < 1.0
        Color scale: 0 (green, always 100%) → n_seeds (red, never 100%)

        Saved : figures/fig_sufficiency_ablation_not100{excl_tag}{suffix}.png
        """
        if not self.results:
            print("⚠ No results loaded — run load_results() first.")
            return

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 6))

        def _build_not100_matrix(filter_keys):
            # cell_vals[(ibc, need)] = list of per-seed pct values
            cell_vals: dict[tuple, list] = {}
            for engine_name, entry in self.results.items():
                if not all(k in engine_name for k in filter_keys):
                    continue
                parsed = self._parse_subfolder_name(engine_name)
                ibc  = parsed.get("IBC")
                need = parsed.get("_need")
                if ibc not in ibc_vals or need not in need_vals:
                    continue
                count_solutions = entry.get("meta", {}).get("count_solutions", {})
                if not count_solutions:
                    continue
                if exclude_1204:
                    count_solutions = {k: v for k, v in count_solutions.items() if not k.startswith("1204")}
                if not count_solutions:
                    continue
                total = len(count_solutions)
                met   = sum(1 for v in count_solutions.values() if v >= need)
                cell_vals.setdefault((ibc, need), []).append(met / total * 100)

            # n_seeds = max list length seen (to set colorbar upper bound)
            n_seeds = max((len(v) for v in cell_vals.values()), default=10)

            matrix = np.full((7, 5), np.nan)
            for (ibc, need), vals in cell_vals.items():
                matrix[ibc - 1, need - 1] = sum(1 for p in vals if p < 100)
            return matrix, n_seeds

        mat_solid,  n_solid  = _build_not100_matrix(filter_keys_solid)
        mat_dashed, n_dashed = _build_not100_matrix(filter_keys_dashed)
        n_seeds = max(n_solid, n_dashed)

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        # Reversed: green = 0 (never fails), red = n_seeds (always fails)
        cmap = plt.get_cmap("RdYlGn_r").copy()
        cmap.set_bad("lightgray")

        titles   = ["w/ adjustment", "w/o adjustment"]
        matrices = [mat_solid, mat_dashed]

        with plt.style.context("default"):
            fig, axes = plt.subplots(1, 2, figsize=(18, 5), sharey=True)
            fig.subplots_adjust(right=0.85, wspace=0.04)

            for ax, matrix, title in zip(axes, matrices, titles):
                display = np.flipud(matrix.T)   # shape (5_need, 7_IBC)
                im = ax.imshow(display, cmap=cmap, vmin=0, vmax=n_seeds, aspect="auto")

                for r in range(5):
                    for c in range(7):
                        val = matrix[c, 4 - r]
                        if np.isnan(val):
                            continue
                        text_color = "white" if val >= n_seeds * 0.75 else "black"
                        ax.text(c, r, f"{int(val)}", ha="center", va="center",
                                fontsize=9, color=text_color, fontweight="bold")

                ax.set_xticks(range(7))
                ax.set_xticklabels([f"Case {i}" for i in ibc_vals], fontsize=12)
                ax.set_yticks(range(5))
                ax.set_yticklabels([str(n) for n in reversed(need_vals)], fontsize=12)
                ax.set_title(title, fontsize=13)

            axes[0].set_ylabel(r"Intervention Threshold $i_{\mathrm{inter}}$", fontsize=14)

            cax  = fig.add_axes([0.87, 0.15, 0.015, 0.7])
            cbar = fig.colorbar(im, cax=cax)
            cbar.set_ticks(range(n_seeds + 1))
            cbar.set_label(
                r"Seeds not reaching 100% sufficiency (count / " + str(n_seeds) + ")",
                fontsize=12,
            )
            cbar.ax.tick_params(labelsize=11)

            excl_tag = "_no1204" if exclude_1204 else "_all"
            fname = f"fig_sufficiency_ablation_not100{excl_tag}{suffix}.png"
            fig.savefig(figures_dir / fname, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/{fname}")

    def plot_solutions_sufficiency_by_clause(self) -> None:
        """
        2×4 grid of 7×7 heatmaps, one panel per regulation clause.
        Each panel: rows = IBC cases (1-7), cols = need level (1-7),
        cell = % of issue instances of that clause with n_solutions >= need.
        Gray cells = clause not present in that IBC case.

        Saved : <output_dir>/../figures/fig_solutions_sufficiency_by_clause.png
        """
        if not self.results:
            print("⚠ No results loaded — run load_results() first.")
            return

        figures_dir = self.output_dir.parent / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        ibc_vals  = list(range(1, 8))
        need_vals = list(range(1, 8))
        clauses   = ["1006_2_1", "1007_1_1", "1009_1", "1017_2", "1020_2", "1104_3", "1204_2"]

        # Build per-clause 7×7 matrices from raw count_solutions
        # cell_data[(clause, ibc, need)] = [n_met, n_total]
        cell_data: Dict[tuple, list] = {}
        for engine_name, entry in self.results.items():
            parsed = self._parse_subfolder_name(engine_name)
            ibc  = parsed.get("IBC")
            need = parsed.get("_need")
            if ibc not in ibc_vals or need not in need_vals:
                continue
            count_solutions = entry.get("meta", {}).get("count_solutions", {})
            for issue_key, n_sol in count_solutions.items():
                clause = issue_key.split("-")[0]
                key = (clause, ibc, need)
                if key not in cell_data:
                    cell_data[key] = [0, 0]
                cell_data[key][1] += 1
                if n_sol >= need:
                    cell_data[key][0] += 1

        clause_matrices = {}
        for clause in clauses:
            mat = np.full((7, 7), np.nan)
            for ibc in ibc_vals:
                for need in need_vals:
                    key = (clause, ibc, need)
                    if key in cell_data and cell_data[key][1] > 0:
                        mat[ibc - 1, need - 1] = cell_data[key][0] / cell_data[key][1] * 100
            clause_matrices[clause] = mat

        cmap = plt.get_cmap("RdYlGn").copy()
        cmap.set_bad("lightgray")

        with plt.style.context("default"):
            fig, axes = plt.subplots(nrows=2, ncols=4, figsize=(16, 10))
            axes_flat = axes.flatten()

            im_ref = None
            for panel_idx, clause in enumerate(clauses):
                ax = axes_flat[panel_idx]
                mat = clause_matrices[clause]
                im = ax.imshow(mat, cmap=cmap, vmin=0, vmax=100, aspect="auto")
                im_ref = im

                for r in range(7):
                    for c in range(7):
                        val = mat[r, c]
                        if np.isnan(val):
                            continue
                        text_color = "white" if val <= 25 else "black"
                        ax.text(c, r, f"{val:.0f}%", ha="center", va="center",
                                fontsize=10, color=text_color, fontweight="bold")

                ax.set_xticks(range(7))
                ax.set_xticklabels([str(n) for n in need_vals], fontsize=11)
                ax.set_yticks(range(7))
                ax.set_yticklabels([f"Case {i}" for i in ibc_vals], fontsize=11)
                ax.set_xlabel("Need Level", fontsize=13)
                ax.set_ylabel("IBC Case", fontsize=13)
                ax.set_title(clause.replace("_", "."), fontsize=13, fontweight="bold")

            # 8th cell: shared colorbar
            legend_ax = axes_flat[7]
            legend_ax.axis("off")
            if im_ref is not None:
                cbar = fig.colorbar(im_ref, ax=legend_ax, fraction=0.6, pad=0.05, shrink=0.8)
                cbar.set_label("Issues meeting threshold (%)", fontsize=12)
                cbar.ax.tick_params(labelsize=11)

            fig.tight_layout()
            path = figures_dir / "fig_solutions_sufficiency_by_clause.png"
            fig.savefig(path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        print(f"  ✓ figure   →  figures/fig_solutions_sufficiency_by_clause.png")

    def get_summary_stats(self) -> Dict[str, Any]:
        """
        Get summary statistics from processed data.
        
        Returns
        -------
        Dict[str, Any]
            Summary statistics including:
            - n_experiments
            - n_configs
            - total_rounds
            - total_samples
            - x_axis_variable
        """
        if self.df is None or self.df.empty:
            return {"error": "No processed data available"}
        
        return {
            "n_experiments": len(self.df),
            "n_configs": self.df["config"].nunique(),
            "total_rounds": self.df["count_rounds"].sum(),
            "total_samples": self.df["count_samples"].sum(),
            "x_axis_variable": self.x_label,
            "x_axis_column": self.x_col,
            "key_columns": [k for k in self.keys if k in self.df.columns],
        }


# ============ Selector ============
class EvaluationSelector:
    """
    Visual analysis and selection interface for a single evaluation condition.

    Takes one condition's data (meta + all_solutions + optional combinations)
    and provides:
        1. Summary dashboard metrics
        2. Solution frequency & overlap analytics
        3. Interactive filtering / browsing helpers
        4. Selection & ranking utilities
        5. JSON export for the companion React dashboard

    Parameters
    ----------
    condition_key : str
        The condition identifier, e.g. "IBC7_ini1_adj1_need5_ablationplan1_ablationadjust1"
    condition_data : dict
        Must contain at minimum ``"meta"`` and ``"all_solutions"`` keys,
        matching the structure produced by ``EvaluationCollector.export_results()``.
    combinations : dict | None
        Optional output from ``EvaluationCombinator.sample_combinations()``.
    """

    def __init__(
        self,
        condition_key: str,
        condition_data: Dict[str, Any],
        combinations: Optional[Dict[str, Any]] = None,
    ):
        self.condition_key = condition_key
        self.meta: Dict[str, Any] = condition_data.get("meta", {})
        self.all_solutions: Dict[str, List[str]] = condition_data.get("all_solutions", {})
        self.combinations: Optional[Dict[str, Any]] = combinations

        # Derived analytics (computed lazily on first access)
        self._frequency_map: Optional[Dict[str, int]] = None
        self._overlap_matrix: Optional[pd.DataFrame] = None
        self._unique_values: Optional[set] = None
        self._shared_values: Optional[Dict[str, List[str]]] = None

        # Selection state
        self.selected_keys: List[str] = []
        self.ranked_combinations: List[Dict[str, Any]] = []

    # ══════════════════════════════════════════════════════════════════
    # ANALYTICS — computed on demand and cached
    # ══════════════════════════════════════════════════════════════════

    @property
    def unique_values(self) -> set:
        """All distinct solution values across every key."""
        if self._unique_values is None:
            self._unique_values = set()
            for vals in self.all_solutions.values():
                self._unique_values.update(vals)
        return self._unique_values

    @property
    def frequency_map(self) -> Dict[str, int]:
        """
        {value: count} — how many *keys* each value appears in.
        """
        if self._frequency_map is None:
            freq: Dict[str, int] = defaultdict(int)
            for vals in self.all_solutions.values():
                for v in set(vals):
                    freq[v] += 1
            self._frequency_map = dict(freq)
        return self._frequency_map

    @property
    def shared_values(self) -> Dict[str, List[str]]:
        """
        {value: [key1, key2, …]} for values appearing in 2+ keys.
        """
        if self._shared_values is None:
            val_to_keys: Dict[str, List[str]] = defaultdict(list)
            for key, vals in self.all_solutions.items():
                for v in set(vals):
                    val_to_keys[v].append(key)
            self._shared_values = {v: ks for v, ks in val_to_keys.items() if len(ks) > 1}
        return self._shared_values

    @property
    def overlap_matrix(self) -> pd.DataFrame:
        """
        Square DataFrame where cell (i, j) = number of shared values
        between key_i and key_j.  Diagonal = total values for that key.
        """
        if self._overlap_matrix is None:
            keys = list(self.all_solutions.keys())
            sets = {k: set(v) for k, v in self.all_solutions.items()}
            n = len(keys)
            matrix = np.zeros((n, n), dtype=int)
            for i in range(n):
                for j in range(n):
                    matrix[i, j] = len(sets[keys[i]] & sets[keys[j]])
            self._overlap_matrix = pd.DataFrame(matrix, index=keys, columns=keys)
        return self._overlap_matrix

    # ══════════════════════════════════════════════════════════════════
    # DASHBOARD SUMMARY
    # ══════════════════════════════════════════════════════════════════

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """
        High-level metrics suitable for the summary dashboard panel.
        """
        count_solutions = self.meta.get("count_solutions", {})
        total_solution_slots = sum(count_solutions.values()) if count_solutions else 0
        return {
            "condition_key": self.condition_key,
            "count_rounds": self.meta.get("count_rounds", 0),
            "count_samples": self.meta.get("count_samples", 0),
            "count_keys": len(self.all_solutions),
            "total_unique_values": len(self.unique_values),
            "total_shared_values": len(self.shared_values),
            "total_solution_slots": total_solution_slots,
            "avg_solutions_per_key": (
                round(np.mean([len(v) for v in self.all_solutions.values()]), 2)
                if self.all_solutions else 0
            ),
            "max_solutions_per_key": (
                max(len(v) for v in self.all_solutions.values())
                if self.all_solutions else 0
            ),
            "combinations_available": self.combinations is not None,
            "combinations_count": (
                self.combinations.get("n", 0) if self.combinations else 0
            ),
        }

    # ══════════════════════════════════════════════════════════════════
    # TABLE / BROWSE helpers
    # ══════════════════════════════════════════════════════════════════

    def get_solutions_table(self) -> pd.DataFrame:
        """
        One-row-per-key table with columns:
        key | n_solutions | solutions | n_shared | shared_with
        """
        rows = []
        for key, vals in self.all_solutions.items():
            val_set = set(vals)
            shared_here = {v: self.shared_values[v] for v in val_set if v in self.shared_values}
            rows.append({
                "key": key,
                "n_solutions": len(vals),
                "solutions": vals,
                "n_shared": len(shared_here),
                "shared_with": shared_here,
            })
        return pd.DataFrame(rows)

    def filter_keys(
        self,
        min_solutions: int = 0,
        max_solutions: Optional[int] = None,
        prefix: Optional[str] = None,
    ) -> List[str]:
        """
        Return keys matching the filter criteria.
        """
        result = []
        for key, vals in self.all_solutions.items():
            n = len(vals)
            if n < min_solutions:
                continue
            if max_solutions is not None and n > max_solutions:
                continue
            if prefix and not key.startswith(prefix):
                continue
            result.append(key)
        return result

    # ══════════════════════════════════════════════════════════════════
    # CHART DATA helpers
    # ══════════════════════════════════════════════════════════════════

    def get_frequency_chart_data(self) -> List[Dict[str, Any]]:
        """
        Bar-chart-ready list: [{key, n_solutions, n_unique, n_shared}, …]
        sorted descending by n_solutions.
        """
        rows = []
        for key, vals in self.all_solutions.items():
            val_set = set(vals)
            n_shared = sum(1 for v in val_set if v in self.shared_values)
            rows.append({
                "key": key,
                "n_solutions": len(vals),
                "n_unique": len(val_set) - n_shared,
                "n_shared": n_shared,
            })
        return sorted(rows, key=lambda r: r["n_solutions"], reverse=True)

    def get_overlap_heatmap_data(self) -> Dict[str, Any]:
        """
        Serialisable overlap matrix + labels for a heatmap chart.
        """
        mat = self.overlap_matrix
        return {
            "labels": list(mat.columns),
            "matrix": mat.values.tolist(),
        }

    def get_value_distribution(self) -> List[Dict[str, Any]]:
        """
        For each unique value: how many keys contain it.
        Useful for scatter / histogram.
        """
        return sorted(
            [{"value": v, "frequency": c} for v, c in self.frequency_map.items()],
            key=lambda r: r["frequency"],
            reverse=True,
        )

    # ══════════════════════════════════════════════════════════════════
    # SELECTION & RANKING
    # ══════════════════════════════════════════════════════════════════

    def select_keys(self, keys: List[str]) -> None:
        """Mark keys as selected (for downstream use)."""
        valid = [k for k in keys if k in self.all_solutions]
        self.selected_keys = valid

    def clear_selection(self) -> None:
        """Reset selection state."""
        self.selected_keys = []
        self.ranked_combinations = []

    def rank_combinations(
        self,
        metric: str = "coverage",
        top_n: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rank sampled combinations by a metric.

        Parameters
        ----------
        metric : str
            "coverage"  — prefer combos that cover more keys via shared values
            "diversity" — prefer combos with more distinct chosen values
            "compactness" — prefer combos with fewest chosen entries (most covered)
        top_n : int | None
            If given, return only the top N.

        Returns
        -------
        List of combo dicts augmented with ``"rank"`` and ``"score"`` fields.
        """
        if not self.combinations:
            return []

        combos = self.combinations.get("combinations", [])
        scored = []
        for combo in combos:
            chosen = combo.get("chosen", {})
            covered = combo.get("covered", {})

            if metric == "coverage":
                score = len(covered)
            elif metric == "diversity":
                score = len(set(chosen.values()))
            elif metric == "compactness":
                score = -len(chosen)  # fewer chosen = better
            else:
                score = len(covered)

            scored.append({**combo, "score": score})

        scored.sort(key=lambda c: c["score"], reverse=True)

        for rank, item in enumerate(scored, 1):
            item["rank"] = rank

        self.ranked_combinations = scored[:top_n] if top_n else scored
        return self.ranked_combinations

    # ══════════════════════════════════════════════════════════════════
    # EXPORT — JSON bundle for the React dashboard
    # ══════════════════════════════════════════════════════════════════

    def export_dashboard_json(self, output_path: "str | Path") -> Path:
        """
        Write a single JSON file containing everything the React
        dashboard needs to render.
        """
        output_path = Path(output_path)
        bundle = {
            "condition_key": self.condition_key,
            "summary": self.get_dashboard_summary(),
            "solutions_table": [
                {
                    "key": k,
                    "n_solutions": len(v),
                    "solutions": v,
                    "count_in_meta": self.meta.get("count_solutions", {}).get(k, 0),
                }
                for k, v in self.all_solutions.items()
            ],
            "frequency_chart": self.get_frequency_chart_data(),
            "overlap_heatmap": self.get_overlap_heatmap_data(),
            "value_distribution": self.get_value_distribution(),
            "combinations": self.combinations,
            "ranked_combinations": self.ranked_combinations or None,
            "selected_keys": self.selected_keys or None,
        }
        with open(output_path, "w") as f:
            json.dump(bundle, f, indent=2, default=str)
        print(f"✓ Dashboard JSON exported: {output_path}")
        return output_path

# # ============ Combinator ============
# class EvaluationCombinator:
#     """
#     Loads a JSON dict of {key: [values]} and supports:
#       1. Finding values shared across multiple keys.
#       2. Sampling N random combinations, each respecting the coverage rule:
#          if a chosen value already appears in a later key's pool, that key is skipped.
#     """

#     def __init__(self, data_source: "str | dict"):
#         if isinstance(data_source, dict):
#             self.data: dict[str, list] = dict(sorted(data_source.items()))
#         else:
#             with open(data_source, "r") as f:
#                 self.data = dict(sorted(json.load(f).items()))
#         self.shared_values: dict = self._find_shared_values()

#     # ------------------------------------------------------------------
#     # Step 1 – data collection
#     # ------------------------------------------------------------------

#     def _find_shared_values(self) -> dict:
#         """
#         Return {value: [key1, key2, ...]} for every value that appears
#         in more than one key. 
#         Returns an empty dict if there are none.
#         """
#         value_to_keys: dict[str, list] = defaultdict(list)
#         for key, values in self.data.items():
#             for val in set(values):  # deduplicate within one key's list
#                 value_to_keys[val].append(key)

#         return {val: keys for val, keys in value_to_keys.items() if len(keys) > 1}

#     # ------------------------------------------------------------------
#     # Step 2 – random combination (internal single draw)
#     # ------------------------------------------------------------------

#     def _random_combination(self, key_order: list, rng: random.Random) -> dict:
#         """
#         Single random draw using the provided *rng* instance.
#         A key is skipped when any value in its pool is already chosen
#         (covered by a shared value picked for an earlier key).

#         Returns
#         -------
#         dict with keys:
#             "chosen"  : {key: value}  — directly assigned
#             "covered" : {key: value}  — skipped because value already in chosen set
#         """
#         chosen: dict = {}
#         covered: dict = {}
#         chosen_values: set = set()

#         for key in key_order:
#             pool = self.data.get(key, [])
#             if not pool:
#                 continue

#             overlap = chosen_values.intersection(pool)
#             if overlap:
#                 covered[key] = next(iter(overlap))  # which shared value covers it
#                 continue

#             val = rng.choice(pool)
#             chosen[key] = val
#             chosen_values.add(val)

#         return {"chosen": chosen, "covered": covered}

#     # ------------------------------------------------------------------
#     # Public API – sample N combinations
#     # ------------------------------------------------------------------

#     def sample_combinations(
#         self,
#         n: int,
#         key_order: list | None = None,
#         seed: int | None = None,
#     ) -> dict[int, dict]:
#         """
#         Draw *n* independent random combinations.

#         Parameters
#         ----------
#         n         : number of combinations to generate.
#         key_order : key traversal order (defaults to alphabetical).
#         seed      : optional integer seed for reproducibility.
#                     The same seed always produces the same sequence of
#                     combinations across separate runs, because a local
#                     random.Random instance is used — no global RNG state
#                     is touched or depended upon.

#         Returns {1: {key: value, ...}, 2: {...}, ..., n: {...}}.
#         """
#         if key_order is None:
#             key_order = list(self.data.keys())

#         # Resolve seed: explicit argument > RANDOM_SEED env var > non-deterministic.
#         # A local random.Random instance is used so the global RNG is never touched.
#         resolved_seed = seed if seed is not None else int(os.getenv("RANDOM_SEED", "2024"))
#         rng = random.Random(resolved_seed)

#         combinations = []
#         for i in range(n):
#             result = self._random_combination(key_order, rng)
#             result["index"] = i + 1
#             combinations.append(result)

#         return {
#             "seed": resolved_seed,
#             "n": n,
#             "combinations": combinations,
#         }

#     # ------------------------------------------------------------------
#     # Greedy set-cover combination
#     # ------------------------------------------------------------------

#     def greedy_combination(
#         self,
#         conflicts: dict | None = None,
#         already_chosen: dict | None = None,
#     ) -> dict:
#         """
#         One deterministic greedy-set-cover combination.
#         Mirrors greedySuggest() in analytics.js.

#         Priority: max coverage -> min conflicts with already-chosen -> alphabetical.

#         Parameters
#         ----------
#         conflicts      : {sol: [conflicting_sol, ...]} from conflicts_summary.json
#         already_chosen : {key: sol} pre-seeded assignments (optional)

#         Returns
#         -------
#         dict with keys:
#             "chosen"  : {key: sol}  -- assigned by greedy
#             "covered" : {key: sol}  -- covered via a shared chosen solution
#         """
#         val_to_keys: dict = defaultdict(list)
#         for key, vals in self.data.items():
#             for val in vals:
#                 val_to_keys[val].append(key)

#         already_chosen = already_chosen or {}
#         keys = list(self.data.keys())

#         covered: set = set(already_chosen.keys())
#         for cv in already_chosen.values():
#             for k in val_to_keys.get(cv, []):
#                 covered.add(k)

#         chosen_vals: set = set(already_chosen.values())
#         suggestions: list = []

#         for _ in range(len(keys)):
#             unresolved = {k for k in keys if k not in covered}
#             if not unresolved:
#                 break

#             candidates: set = set()
#             for k in unresolved:
#                 for sol in self.data.get(k, []):
#                     candidates.add(sol)

#             best = None
#             best_cov = 0
#             best_conflict = float("inf")

#             for sol in candidates:
#                 if sol in chosen_vals:
#                     continue
#                 cov = sum(1 for k in val_to_keys.get(sol, []) if k in unresolved)
#                 if cov == 0:
#                     continue
#                 n_conflicts = sum(
#                     1 for c in (conflicts or {}).get(sol, []) if c in chosen_vals
#                 )
#                 if (
#                     cov > best_cov
#                     or (cov == best_cov and n_conflicts < best_conflict)
#                     or (cov == best_cov and n_conflicts == best_conflict
#                         and (best is None or sol < best))
#                 ):
#                     best = sol
#                     best_cov = cov
#                     best_conflict = n_conflicts

#             if best is None:
#                 break

#             primary_key = min(
#                 (k for k in unresolved if best in self.data.get(k, [])),
#                 default=None,
#             )
#             if primary_key is None:
#                 break

#             suggestions.append({"key": primary_key, "sol": best})
#             chosen_vals.add(best)
#             for k in val_to_keys.get(best, []):
#                 covered.add(k)

#         chosen = {s["key"]: s["sol"] for s in suggestions}
#         covered_dict: dict = {}
#         for k in keys:
#             if k not in chosen and k in covered:
#                 for sol, ks in val_to_keys.items():
#                     if sol in chosen_vals and k in ks:
#                         covered_dict[k] = sol
#                         break

#         return {"chosen": chosen, "covered": covered_dict}

#     # ------------------------------------------------------------------
#     # Quasi-greedy sampling (top-K per round)
#     # ------------------------------------------------------------------

#     def sample_greedy_combinations(
#         self,
#         n: int,
#         top_k: int = 3,
#         conflicts: dict | None = None,
#         already_chosen: dict | None = None,
#         seed: int | None = None,
#     ) -> dict:
#         """
#         Draw *n* quasi-greedy combinations using top-K sampling.

#         Each round of the greedy loop scores all candidates exactly as
#         greedy_combination() does, but instead of always taking the
#         single best, it randomly samples from the top-K by score.
#         This produces N distinct high-quality combinations rather than
#         one deterministic one.

#         top_k=1 is equivalent to greedy_combination() (deterministic).
#         top_k=inf approaches random sampling.

#         Parameters
#         ----------
#         n         : number of combinations to generate
#         top_k     : candidates to sample from each greedy round (default 3)
#         conflicts : {sol: [conflicting_sol, ...]} from conflicts_summary.json
#         already_chosen : {key: sol} pre-seeded assignments (optional)
#         seed      : random seed for reproducibility

#         Returns
#         -------
#         Same structure as sample_combinations():
#             {"seed": int, "n": int, "top_k": int, "combinations": [...]}
#         """
#         resolved_seed = seed if seed is not None else int(os.getenv("RANDOM_SEED", "2024"))
#         rng = random.Random(resolved_seed)

#         val_to_keys: dict = defaultdict(list)
#         for key, vals in self.data.items():
#             for val in vals:
#                 val_to_keys[val].append(key)

#         base_already_chosen = already_chosen or {}
#         keys = list(self.data.keys())
#         combinations = []

#         for i in range(n):
#             covered: set = set(base_already_chosen.keys())
#             for cv in base_already_chosen.values():
#                 for k in val_to_keys.get(cv, []):
#                     covered.add(k)

#             chosen_vals: set = set(base_already_chosen.values())
#             suggestions: list = []

#             for _ in range(len(keys)):
#                 unresolved = {k for k in keys if k not in covered}
#                 if not unresolved:
#                     break

#                 candidates: set = set()
#                 for k in unresolved:
#                     for sol in self.data.get(k, []):
#                         candidates.add(sol)

#                 # Score all candidates
#                 scored = []
#                 for sol in candidates:
#                     if sol in chosen_vals:
#                         continue
#                     cov = sum(1 for k in val_to_keys.get(sol, []) if k in unresolved)
#                     if cov == 0:
#                         continue
#                     n_conflicts = sum(
#                         1 for c in (conflicts or {}).get(sol, []) if c in chosen_vals
#                     )
#                     scored.append((sol, cov, n_conflicts))

#                 if not scored:
#                     break

#                 # Sort by (cov desc, n_conflicts asc, alphabetical asc), take top-K
#                 scored.sort(key=lambda x: (-x[1], x[2], x[0]))
#                 pool = [s[0] for s in scored[:top_k]]
#                 best = rng.choice(pool)

#                 primary_key = min(
#                     (k for k in unresolved if best in self.data.get(k, [])),
#                     default=None,
#                 )
#                 if primary_key is None:
#                     break

#                 suggestions.append({"key": primary_key, "sol": best})
#                 chosen_vals.add(best)
#                 for k in val_to_keys.get(best, []):
#                     covered.add(k)

#             chosen = {s["key"]: s["sol"] for s in suggestions}
#             covered_dict: dict = {}
#             for k in keys:
#                 if k not in chosen and k in covered:
#                     for sol, ks in val_to_keys.items():
#                         if sol in chosen_vals and k in ks:
#                             covered_dict[k] = sol
#                             break

#             combinations.append({"index": i + 1, "chosen": chosen, "covered": covered_dict})

#         return {
#             "seed": resolved_seed,
#             "n": n,
#             "top_k": top_k,
#             "combinations": combinations,
#         }
