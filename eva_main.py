from pathlib import Path
import json
import pprint
import shutil
import subprocess

import sys
import time
from Interfaces.EvaluationEngine import EvaluationCollector

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# ═══════════════════════════════════════════════════════════════════
# 0. CONFIGURATION
# ═══════════════════════════════════════════════════════════════════
DIR_RES          = PROJECT_ROOT / "res"
DIR_ENGINES  = DIR_RES / "engines"
DIR_OUTPUTS   = DIR_RES / "results"
DIR_DASHBOARD = PROJECT_ROOT / "dashboard"
ALL_KEYS = ["IBC", "_ini", "_adj", "_need", "_ablationadjust", "_seed"]

# visualization plot 
PLOT_FILTER_KEYS =[
    ["_ini1","_adj1","_ablationadjust0"],
    ["_ini1","_adj1","_ablationadjust1"],
    ["_ini1","_adj2","_ablationadjust0"],
    ["_ini1","_adj2","_ablationadjust1"]
    ]

# visualization - Ablation
PLOT_ABLATION_SHARED_LIST = [
    ["_ini1", "_adj1"],
]
# ═══════════════════════════════════════════════════════════════════
# 1. COLLECT — load pkl engines, build results_summary.json
# ═══════════════════════════════════════════════════════════════════

def collect(
    base_dir: Path = DIR_ENGINES,
    output_dir: Path = DIR_OUTPUTS,
    keys: list = ALL_KEYS,
    export_format: str = "both",
):
    evaluator = EvaluationCollector(
        base_dir=base_dir,
        output_dir=output_dir,
        keys=keys
    )

    evaluator.load_results(verbose=False)
    print(f"  ✓ load     →  {len(evaluator.results)} engines")

    evaluator.process_results(verbose=False)
    print(f"  ✓ process  →  {len(evaluator.df)} experiments  ({evaluator.df['config'].nunique()} configs)")

    evaluator.export_results(format=export_format, verbose=False)
    print(f"  ✓ export   →  results_summary.json + results_counts.csv")

    evaluator.merge_operations(verbose=False)
    print(f"  ✓ merge    →  operations_summary.json  ({evaluator._save_ops_n_files} files, {len(evaluator._save_ops_merged)} ops)")

    _, n_items, n_links = evaluator.detect_conflicts(verbose=False)
    print(f"  ✓ conflicts →  conflicts_summary.json  ({n_items} items, {n_links} conflict links)")

    print(f"\n✓ Collect complete → {output_dir}")

# ═══════════════════════════════════════════════════════════════════
# 2. PLOT — generate figures from collected results
# ═══════════════════════════════════════════════════════════════════
def plot(
    base_dir: Path = DIR_ENGINES,
    output_dir: Path = DIR_OUTPUTS,
    keys: list = ALL_KEYS,
):  
    for filter_keys in PLOT_FILTER_KEYS:
        evaluator = EvaluationCollector(
            base_dir=base_dir,
            output_dir=output_dir,
            keys=keys
        )
        evaluator.load_from_json(verbose=False)
        evaluator.process_results(verbose=False)

        suffix = evaluator.apply_filter(filter_keys)
        if suffix is None:
            continue
        evaluator.plot_res_sampling(suffix=suffix)
        evaluator.plot_res_threshold_sufficiency(suffix=suffix, exclude_1204=False)
        evaluator.plot_res_threshold_sufficiency(suffix=suffix, exclude_1204=True)

    print(f"\n✓ Plot complete → {output_dir.parent / 'figures'}")

def plot_average(
    base_dir: Path = DIR_ENGINES,
    output_dir: Path = DIR_OUTPUTS,
    keys: list = ALL_KEYS,
):
    for filter_keys in PLOT_FILTER_KEYS:
        evaluator = EvaluationCollector(
            base_dir=base_dir,
            output_dir=output_dir,
            keys=keys
        )
        evaluator.load_from_json(verbose=False)
        evaluator.process_results(verbose=False)

        suffix = evaluator.apply_filter(filter_keys)
        if suffix is None:
            continue
        evaluator.plot_average(suffix=suffix)
        evaluator.plot_average_box(suffix=suffix)
        evaluator.plot_average_combined(suffix=suffix)

    print(f"\n✓ Plot average complete → {output_dir.parent / 'figures'}")

def plot_ablation(
    base_dir: Path = DIR_ENGINES,
    output_dir: Path = DIR_OUTPUTS,
    keys: list = ALL_KEYS,
):
    for shared in PLOT_ABLATION_SHARED_LIST:
        evaluator = EvaluationCollector(
            base_dir=base_dir,
            output_dir=output_dir,
            keys=keys
        )

        evaluator.load_from_json(verbose=False)
        evaluator.process_results(verbose=False)

        evaluator.plot_res_sampling_ablation(
            filter_keys_solid=shared + ["_ablationadjust0"],
            filter_keys_dashed=shared + ["_ablationadjust1"],
            suffix="".join(shared),
        )

    print(f"\n✓ Plot ablation complete → {output_dir.parent / 'figures'}")


def plot_average_ablation(
    base_dir: Path = DIR_ENGINES,
    output_dir: Path = DIR_OUTPUTS,
    keys: list = ALL_KEYS,
):
    for shared in PLOT_ABLATION_SHARED_LIST:
        evaluator = EvaluationCollector(
            base_dir=base_dir,
            output_dir=output_dir,
            keys=keys
        )
        evaluator.load_from_json(verbose=False)
        evaluator.process_results(verbose=False)

        evaluator.plot_average_ablation_line(
            filter_keys_solid=shared + ["_ablationadjust0"],
            filter_keys_dashed=shared + ["_ablationadjust1"],
            suffix="".join(shared),
        )
        evaluator.plot_average_ablation_box(
            filter_keys_solid=shared + ["_ablationadjust0"],
            filter_keys_dashed=shared + ["_ablationadjust1"],
            suffix="".join(shared),
        )
        for excl in [False, True]:
            evaluator.plot_sufficiency_ablation(
                filter_keys_solid=shared + ["_ablationadjust0"],
                filter_keys_dashed=shared + ["_ablationadjust1"],
                suffix="".join(shared),
                exclude_1204=excl,
            #     top_n=6,
            )

    print(f"\n✓ Plot average ablation complete → {output_dir.parent / 'figures'}")

# ═══════════════════════════════════════════════════════════════════
# 3. DASHBOARD — serve results and open browser
# ═══════════════════════════════════════════════════════════════════

def dashboard(
    results_dir: Path = DIR_OUTPUTS,
    dashboard_dir: Path = DIR_DASHBOARD,
    port: int = 5173,
    install: bool = False,
):
    """
    Launch the React dashboard.
    Steps:
        1. Copy results_summary.json + operations_summary.json into dashboard/public/data/
        2. Run `npm install` if node_modules is missing or install=True
        3. Run `npm run dev` (Vite dev server) — opens browser automatically
    Parameters
    ----------
    results_dir  : Directory containing results_summary.json
    dashboard_dir: Directory containing the React app (package.json)
    port         : Dev server port (default 5173)
    install      : Force `npm install` even if node_modules exists
    """

    # ── Validate paths ──────────────────────────────────────────────
    if not dashboard_dir.exists():
        print(f"✗ Dashboard directory not found: {dashboard_dir}")
        print(f"  Expected: {dashboard_dir}/package.json, src/, ...")
        return

    if not (dashboard_dir / "package.json").exists():
        print(f"✗ No package.json found in {dashboard_dir}")
        return

    # ── Copy results JSONs → dashboard/public/data/ ─────────────────
    data_dir = dashboard_dir / "public" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    for filename in ["results_summary.json", "operations_summary.json", "conflicts_summary.json"]:
        src = results_dir / filename
        if src.exists():
            dest = data_dir / filename
            shutil.copy2(src, dest)
            print(f"✓ Copied {filename} → {dest}")
        else:
            print(f"⚠ {filename} not found in {results_dir}")

    # ── npm install (if needed) ─────────────────────────────────────
    if not (dashboard_dir / "node_modules").exists() or install:
        print("\n📦 Installing dependencies...")
        result = subprocess.run(["npm", "install"], cwd=dashboard_dir, capture_output=False, shell=True)
        if result.returncode != 0:
            print("✗ npm install failed. Make sure Node.js is installed: https://nodejs.org/")
            return
        print("✓ Dependencies installed.")
    else:
        print("✓ node_modules found, skipping install.")

    # ── Launch dev server ───────────────────────────────────────────
    sep = "=" * 60
    print(f"\n{sep}")
    print(f"  🚀 Launching dashboard")
    print(f"  URL : http://localhost:{port}")
    print(f"  Dir : {dashboard_dir}")
    print(f"{sep}")
    print(f"\n  Browser will open automatically. Press Ctrl+C to stop.\n")

    try:
        subprocess.run(["npm", "run", "dev", "--", "--port", str(port)], cwd=dashboard_dir, shell=True)
    except KeyboardInterrupt:
        print("\n✓ Dashboard stopped.")

# ═══════════════════════════════════════════════════════════════════
# 3. TIME
# ═══════════════════════════════════════════════════════════════════
def get_run_time(output_dir: Path = DIR_OUTPUTS):
    import csv
    import matplotlib.pyplot as plt

    # Same palette/markers as plot_res_sampling — darkened ~20%
    COLORS  = ["#155882", "#911a1a", "#1d6b1d", "#b55a09", "#634591", "#5e3832", "#9a4f82"]
    MARKERS = ["o", "s", "^", "D", "v", "P", "X"]

    csv_path = output_dir / "runtime.csv"
    if not csv_path.exists():
        print(f"✗ runtime.csv not found: {csv_path}")
        return

    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = [row for row in reader]

    # Separate Issues metadata row from data rows, then sort ascending by Case
    issues_row = None
    data_rows  = []
    for row in rows:
        if row["Case"] == "Issues":
            issues_row = row
        else:
            data_rows.append(row)
    rows = sorted(data_rows, key=lambda r: int(r["Case"]))
    ibc_cols = [k for k in rows[0] if k != "Case"]   # ["1","2",…,"7"]
    ibc_vals = [int(c) for c in ibc_cols]

    # ── Print table ──────────────────────────────────────────────────
    header = f"  {'Case':>6}  {'Mean (s)':>10}  {'Std (s)':>9}  {'Min (s)':>9}  {'Max (s)':>9}  " + \
             "  ".join(f"Run {c}" for c in ibc_cols)
    sep = "-" * len(header)
    print(f"\n{'Runtime Summary':^{len(header)}}")
    print(sep)
    print(header)
    print(sep)
    for row in rows:
        vals = [float(row[c]) for c in ibc_cols]
        n = len(vals)
        mean = sum(vals) / n
        std = (sum((v - mean) ** 2 for v in vals) / n) ** 0.5
        runs_str = "  ".join(f"{v:>7.2f}" for v in vals)
        print(f"  {row['Case']:>6}  {mean:>10.2f}  {std:>9.2f}  {min(vals):>9.2f}  {max(vals):>9.2f}  {runs_str}")
    print(sep)

    # ── Plot — grouped bar chart, same color style as plot_res_sampling ─
    import numpy as np
    figures_dir = output_dir.parent / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    n_need   = len(rows)
    bar_width = 0.14
    offsets   = np.linspace(-(n_need - 1) / 2, (n_need - 1) / 2, n_need) * bar_width
    x         = np.arange(len(ibc_vals))

    with plt.style.context("default"):
        fig, ax = plt.subplots(figsize=(16, 6))

        for i, row in enumerate(rows):
            need = int(row["Case"])
            vals = [float(row[c]) for c in ibc_cols]
            idx  = need - 1   # 0-based, matches plot_res_sampling (need=1→COLORS[0])
            bars = ax.bar(
                x + offsets[i], vals,
                bar_width,
                color=COLORS[idx],
                alpha=0.75,
                label=rf"$i_{{\mathrm{{inter}}}}$ = {need}",
            )
            for bar, val in zip(bars, vals):
                ax.annotate(
                    f"{val:.1f}",
                    xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    xytext=(-5, 4),
                    textcoords="offset points",
                    ha="center", va="bottom",
                    fontsize=11, color=COLORS[idx],
                )

        ax.set_xticks(x)
        if issues_row:
            xlabels = [f"Case {i}\n({int(float(issues_row[c]))} issues)"
                       for i, c in zip(ibc_vals, ibc_cols)]
        else:
            xlabels = [f"Case {i}" for i in ibc_vals]
        ax.set_xticklabels(xlabels, fontsize=13)
        ax.set_ylabel("Runtime (min)", fontsize=15)
        ax.tick_params(axis="y", labelsize=13)
        ax.legend(fontsize=15, framealpha=0.5)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

        fig.tight_layout()
        path = figures_dir / "fig_runtime.png"
        fig.savefig(path, dpi=300, bbox_inches="tight")
        plt.close(fig)

    print(f"  ✓ figure   →  figures/fig_runtime.png")
    print(f"\n✓ Runtime complete → {output_dir}")

# ═══════════════════════════════════════════════════════════════════
# CLI entry point
# ═══════════════════════════════════════════════════════════════════

# def main():
#     plot_random()

if __name__ == "__main__":
    
    # main()

    # ── Parse simple CLI args ──────────────────────────────────────────
    #   python eva_main.py all            → collect + plot + dashboard + combine

    args = set(sys.argv[1:])
    run_collect              = "collect"              in args or "all" in args
    run_plot                 = "plot"                 in args or "all" in args
    run_plot_average         = "plot-average"         in args or "all" in args
    run_plot_ablation        = "plot-ablation"        in args or "all" in args
    run_plot_average_ablation= "plot-average-ablation"in args or "all" in args
    run_dashboard            = "dashboard"            in args or "all" in args
    run_time           = "time"           in args or "all" in args

    #   python eva_main.py collect        → load engines, build results_summary.json
    if run_collect:
        collect()

    #   python eva_main.py plot           → generate figures from collected results
    if run_plot:
        plot()

    #   python eva_main.py plot-average   → mean ± std across seeds
    if run_plot_average:
        plot_average()

    #   python eva_main.py plot-ablation          → generate ablation figures
    if run_plot_ablation:
        plot_ablation()

    #   python eva_main.py plot-average-ablation  → seed-averaged line + box ablation
    if run_plot_average_ablation:
        plot_average_ablation()

    #   python eva_main.py dashboard      → copy JSONs to public/data/, launch Vite dev server
    if run_dashboard:
        dashboard()

    if run_time:
        get_run_time()


