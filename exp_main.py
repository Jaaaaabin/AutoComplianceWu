"""
Experiment runner: builds the plan-react graph for each engine run
and writes figures to res/figures/exploration/<PROJECT_NAME>/.
"""

import json
from pathlib import Path

from Interfaces.plot.rev_graphs import (
    PlanReactGraph,
    plot_graph_hierarchical,
)

# ── Constants ─────────────────────────────────────────────────────────────────

PROJECT_NAMES = [
    "IBC1_ini1_adj1_need2_ablationadjust0_seed5",
    "IBC2_ini1_adj1_need2_ablationadjust0_seed3",
    "IBC7_ini1_adj1_need2_ablationadjust0_seed5",
]

_ROOT      = Path(__file__).parent
_ENGINES   = _ROOT / "res" / "engines"
_FIGURES   = _ROOT / "res" / "figures" / "exploration"
_OPS_FILE  = _ROOT / "res" / "results" / "operations_summary.json"
_ICONS_DIR = _ROOT / "dashboard" / "public" / "icons"

# ── Main ──────────────────────────────────────────────────────────────────────

def run(project_name: str, ops_data: dict) -> None:
    log_dir    = _ENGINES / project_name
    output_dir = _FIGURES  / project_name
    output_dir.mkdir(parents=True, exist_ok=True)

    graph = PlanReactGraph.from_log_files(log_dir, validate=True)

    plot_graph_hierarchical(
        graph,
        output_dir / "fig-res-exploration-process-graph.png",
        ops_data=ops_data,
        icons_dir=_ICONS_DIR,
    )


def main():
    with open(_OPS_FILE, 'r', encoding='utf-8') as f:
        ops_data = json.load(f)

    for project_name in PROJECT_NAMES:
        print(f"\n{'─' * 60}")
        print(f"  {project_name}")
        print(f"{'─' * 60}")
        run(project_name, ops_data)


if __name__ == "__main__":
    main()
