from __future__ import annotations

import os
import json
from typing import Optional, List, Dict, Any, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output

from Interfaces.utils import get_project_root

# Optional: clustering
from scipy.cluster.hierarchy import linkage, leaves_list
from scipy.spatial.distance import pdist
from scipy.stats import zscore

# Optional: dash_bio Clustergram
try:
    import dash_bio as dashbio
    _HAS_DASH_BIO = True
except Exception:
    _HAS_DASH_BIO = False

class OperationIssueMatrixViz(object):
    """
    Multi-clause operations × issues visualization with column clustering.

    - Rows = model_id (each is an "operation" instance in your data structure)
    - Columns = (issue_clause, issue_key) pairs (flattened label "clause|key" for display)
    - Cell = percent_delta_to_required (fallback to computed % if missing)

    Colors:
      worse (negative) → red, unchanged (0) → grey, better (positive) → blue

    Clustering:
      - cluster_strategy='by_clause' (default): cluster columns within each clause, then concatenate
      - cluster_strategy='global': cluster columns across all clauses together
      - cluster_strategy='none': keep original order
    """

    # ============================================================================
    # INITIALIZATION
    # ============================================================================

    def __init__(
        self,
        json_path: str,
        issue_clauses: Optional[List[str]] = None,
        issue_keys_map: Optional[Dict[str, List[str]]] = None,
        title: Optional[str] = None,
        cluster_strategy: str = "by_clause",
        use_dash_bio: bool = False,
        transpose_axes: bool = True,
    ):
        """Initialize visualization parameters and data containers."""
        self.json_path = json_path
        self.issue_clauses = issue_clauses
        self.issue_keys_map = issue_keys_map
        self.title = title or ("Δ (percent) to required — issues × operations" if transpose_axes else "Δ (percent) to required — operations × issues")
        self.cluster_strategy = cluster_strategy
        self.use_dash_bio = use_dash_bio and _HAS_DASH_BIO
        self.transpose_axes = transpose_axes

        self._data = {}
        self.delta_df = pd.DataFrame()
        self.col_meta = []
    
    # ============================================================================
    # DATA LOADING
    # ============================================================================

    def load_data(self) -> None:
        """Load JSON data from file."""
        try:
            if not os.path.exists(self.json_path):
                raise FileNotFoundError(f"File not found: {self.json_path}")
                
            with open(self.json_path, "r", encoding="utf-8") as f:
                self._data = json.load(f)
                
        except Exception as e:
            print(f"ERROR loading data: {e}")
            raise

    # ============================================================================
    # DATA STRUCTURE DETECTION
    # ============================================================================

    def _meta_initial_issue_keys(self) -> Optional[List[str]]:
        """Extract initial issue keys from metadata."""
        meta = self._data.get("metadata") if isinstance(self._data, dict) else None
        
        if not isinstance(meta, dict):
            return None
            
        keys = meta.get("initial_issue_keys")
        
        if isinstance(keys, list) and all(isinstance(x, str) for x in keys):
            return keys
        return None

    def detect_from_metadata(self) -> Tuple[List[str], Dict[str, List[str]]]:
        """Detect clauses and keys from metadata."""
        all_keys = self._meta_initial_issue_keys()
        clauses = []
        keys_map = {}

        if not all_keys:
            return clauses, keys_map

        clause_to_keys = {}
        
        for token in all_keys:
            if "-" not in token:
                continue
            clause, issue_key = token.split("-", 1)
            
            if clause and issue_key:
                if clause not in clause_to_keys:
                    clause_to_keys[clause] = set()
                clause_to_keys[clause].add(issue_key)

        clauses = sorted(clause_to_keys.keys())
        keys_map = {c: sorted(list(kset)) for c, kset in clause_to_keys.items()}
        
        return clauses, keys_map
    
    def _detect_clauses_from_operation(self) -> List[str]:
        """Detect clauses from operation data."""
        ops = self._data.get("operation", {}) or {}
        
        seen = set()
        for op_id, clause_map in ops.items():
            if isinstance(clause_map, dict):
                for clause, issue_map in clause_map.items():
                    if isinstance(issue_map, dict):
                        seen.add(clause)
        
        return sorted(seen)

    def _detect_issue_keys_for_clause_from_operation(self, clause: str) -> List[str]:
        """Detect issue keys for a specific clause from operation data."""
        ops = self._data.get("operation", {}) or {}
        cnt = {}
        
        for op_id, clause_map in ops.items():
            if not isinstance(clause_map, dict):
                continue
            issue_map = clause_map.get(clause, {})
            if not isinstance(issue_map, dict):
                continue
            for k in issue_map.keys():
                cnt[k] = cnt.get(k, 0) + 1
        
        return [k for k, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]
    
    def autodetect_clauses_and_keys(self) -> Tuple[List[str], Dict[str, List[str]]]:
        """Auto-detect clauses and keys from metadata or operation data."""
        if not self._data:
            self.load_data()

        clauses_meta, keys_map_meta = self.detect_from_metadata()
        if clauses_meta and keys_map_meta:
            return clauses_meta, keys_map_meta
        
        clauses = self._detect_clauses_from_operation()
        keys_map = {c: self._detect_issue_keys_for_clause_from_operation(c) for c in clauses}
        
        return clauses, keys_map

    # ============================================================================
    # MATRIX CONSTRUCTION
    # ============================================================================

    def build_delta_matrix(self) -> pd.DataFrame:
        """Build delta matrix from operation data with resolve/no-reference masks."""
        if not self._data:
            self.load_data()

        ops = self._data.get("operation", {}) or {}

        if self.issue_clauses is None or self.issue_keys_map is None:
            clauses, keys_map = self.autodetect_clauses_and_keys()
        else:
            clauses = self.issue_clauses
            keys_map = self.issue_keys_map

        cols = []
        self.col_meta = []
        for c in clauses:
            for k in keys_map.get(c, []):
                col_name = "{}|{}".format(c, k)
                cols.append(col_name)
                self.col_meta.append((c, k))

        model_ids = sorted(ops.keys())
        
        if not model_ids or not cols:
            return pd.DataFrame()

        mat = pd.DataFrame(index=model_ids, columns=cols, dtype=float)
        mask_resolve = pd.DataFrame(False, index=model_ids, columns=cols)
        mask_noref = pd.DataFrame(False, index=model_ids, columns=cols)

        filled_cells = 0
        resolve_cells = 0
        noref_cells = 0
        
        for model_id, clause_map in ops.items():
            if not isinstance(clause_map, dict):
                continue
                
            for c in clauses:
                issue_map = clause_map.get(c, {})
                if not isinstance(issue_map, dict):
                    continue
                    
                for k in keys_map.get(c, []):
                    full_issue_key = f"{c}-{k}"
                    rec = issue_map.get(full_issue_key, {})
                    col_name = "{}|{}".format(c, k)

                    val = np.nan
                    if isinstance(rec, dict) and rec:
                        val = rec.get("percent_delta_to_required")
                        if val is None:
                            delta = rec.get("delta_to_required")
                            req = rec.get("required") or 0
                            if (delta is not None) and req:
                                val = (float(delta) / float(req)) * 100.0
                        
                        try:
                            val = float(val) if val is not None else np.nan
                        except (ValueError, TypeError):
                            val = np.nan
                                
                        if not np.isnan(val):
                            filled_cells += 1
                            
                    mat.loc[model_id, col_name] = val

                    status = self._status_from_record(rec)
                    if status == "resolve":
                        mask_resolve.loc[model_id, col_name] = True
                        resolve_cells += 1
                    elif status == "operation_has_no_reference":
                        mask_noref.loc[model_id, col_name] = True
                        noref_cells += 1

        print(f"Matrix: {filled_cells} numeric, {resolve_cells} resolve, {noref_cells} no-ref")

        self.delta_df = mat
        self._mask_df_resolve = mask_resolve
        self._mask_df_noref = mask_noref
        
        return mat

    # ============================================================================
    # UTILITY FUNCTIONS
    # ============================================================================

    @staticmethod
    def _auto_percent_scale(arr: np.ndarray) -> Tuple[np.ndarray, bool]:
        """Auto-scale values to percentage if they appear to be decimals."""
        a = np.array(arr, dtype=float)
        
        if not np.isfinite(a).any():
            return a, False
            
        max_abs = float(np.nanmax(np.abs(a)))
        
        if max_abs <= 1.0:
            return a * 100.0, True
        return a, False

    @staticmethod
    def _status_from_record(rec: Dict[str, Any]) -> Optional[str]:
        """Extract status from record (resolve, operation_has_no_reference)."""
        if not isinstance(rec, dict):
            return None

        if bool(rec.get("resolve")):
            return "resolve"
        if bool(rec.get("operation_has_no_reference")):
            return "operation_has_no_reference"

        for key in ("status", "label", "state", "tag", "category"):
            val = rec.get(key)
            if isinstance(val, str):
                low = val.strip().lower()
                if low == "resolve" or low == "resolved":
                    return "resolve"
                if low == "operation_has_no_reference" or low == "no_reference":
                    return "operation_has_no_reference"

        return None
    
    # ============================================================================
    # CLUSTERING
    # ============================================================================

    @staticmethod
    def _cluster_order(X: np.ndarray) -> List[int]:
        """Compute hierarchical clustering order for columns."""
        if X.ndim != 2 or X.shape[1] <= 1:
            return list(range(X.shape[1] if X.ndim == 2 else 0))

        X = np.nan_to_num(X, nan=0.0)
        
        if X.shape[0] > 1:
            X = zscore(X, axis=0, nan_policy="omit")
            X = np.nan_to_num(X, nan=0.0)

        try:
            D = pdist(X.T, metric="euclidean")
            
            if D.size == 0:
                return list(range(X.shape[1]))

            Z = linkage(D, method="ward")
            order = leaves_list(Z).tolist()
            return order
            
        except Exception:
            return list(range(X.shape[1]))

    def order_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply clustering strategy to reorder columns."""
        if self.cluster_strategy == "none" or df.shape[1] <= 1:
            return df

        col_pairs = [tuple(col.split("|", 1)) for col in df.columns]
        col_pairs = [(c, k if len(k) else "") for c, k in col_pairs]

        if self.cluster_strategy == "global":
            order = self._cluster_order(df.values)
            return df.iloc[:, order]

        out_cols: List[str] = []
        clauses_in_df = []
        for (c, _) in [(c, k) for (c, k) in self.col_meta if f"{c}|{k}" in df.columns]:
            if c not in clauses_in_df:
                clauses_in_df.append(c)

        for c in clauses_in_df:
            block_cols = [col for col in df.columns if col.startswith("{}|".format(c))]
            
            if len(block_cols) <= 1:
                out_cols.extend(block_cols)
                continue
                
            block = df[block_cols]
            block_order = self._cluster_order(block.values)
            reordered_block_cols = [block_cols[i] for i in block_order]
            out_cols.extend(reordered_block_cols)

        return df[out_cols]

    @staticmethod
    def _symmetric_bounds(z: np.ndarray) -> float:
        """Compute symmetric bounds for color scaling."""
        if np.isfinite(z).any():
            s = float(np.nanmax(np.abs(z)))
            return s if s > 0 else 1.0
        return 1.0

    # ============================================================================
    # VISUALIZATION
    # ============================================================================

    def make_heatmap(self, df: pd.DataFrame, title: Optional[str] = None) -> go.Figure:
        """Create main heatmap with discrete state overlays."""
        z_raw = df.values.astype(float)
        z_scaled, did_scale = self._auto_percent_scale(z_raw)

        # Transpose the data if NOT using default orientation
        if not self.transpose_axes:
            z_scaled = z_scaled.T
            x_labels = df.index.tolist()  # Operations become X-axis
            y_labels = df.columns.tolist()  # Issues become Y-axis
            hover_x_label = "Operation"
            hover_y_label = "Issue"
        else:
            x_labels = df.columns.tolist()  # Issues remain X-axis (default)
            y_labels = df.index.tolist()  # Operations remain Y-axis (default)
            hover_x_label = "Issue"
            hover_y_label = "Operation"

        s = self._symmetric_bounds(z_scaled)
        zmin, zmax = -s, s

        colorscale = [
            [0.0,  "#d74747"],  # red (worse)
            [0.5,  "#ffffff"],  # grey (unchanged)
            [1.0,  "#178add"],  # blue (better)
        ]

        fig = go.Figure()

        fig.add_trace(go.Heatmap(
            z=z_scaled,
            x=x_labels,
            y=y_labels,
            zmin=zmin, zmax=zmax, zmid=0,
            colorscale=colorscale,
            xgap=2,  # horizontal gap between cells
            ygap=2,  # vertical gap between cells
            colorbar=dict(
                title=dict(
                    text="% Δ to required" if did_scale else "Δ to required",
                    side="bottom"
                ),
                ticksuffix="%" if did_scale else "",
                len=0.6  # Make colorbar shorter (60% of default length)
            ),
            hovertemplate=(
                f"{hover_y_label}: %{{y}}<br>"
                f"{hover_x_label}: %{{x}}<br>"
                "%{z:.2f}" + ("%" if did_scale else "") + " Δ to required"
                "<extra></extra>"
            ),
            showscale=True,
            hoverongaps=False,
        ))

        if hasattr(self, "_mask_df_resolve"):
            mr = self._mask_df_resolve.reindex(index=df.index, columns=df.columns).fillna(False)
            z_resolve = np.where(mr.values, 1.0, np.nan)
            if not self.transpose_axes:
                z_resolve = z_resolve.T
            fig.add_trace(go.Heatmap(
                z=z_resolve,
                x=x_labels,
                y=y_labels,
                zmin=0, zmax=1,
                colorscale=[[0, "#2ca02c"], [1, "#2ca02c"]],
                xgap=2,  # horizontal gap between cells
                ygap=2,  # vertical gap between cells
                showscale=False,
                hovertemplate=(
                    f"{hover_y_label}: %{{y}}<br>"
                    f"{hover_x_label}: %{{x}}<br>"
                    "resolve"
                    "<extra></extra>"
                ),
            ))

        if hasattr(self, "_mask_df_noref"):
            mn = self._mask_df_noref.reindex(index=df.index, columns=df.columns).fillna(False)
            z_noref = np.where(mn.values, 1.0, np.nan)
            if not self.transpose_axes:
                z_noref = z_noref.T
            fig.add_trace(go.Heatmap(
                z=z_noref,
                x=x_labels,
                y=y_labels,
                zmin=0, zmax=1,
                colorscale=[[0, "#ffdf00"], [1, "#ffdf00"]],
                xgap=2,  # horizontal gap between cells
                ygap=2,  # vertical gap between cells
                showscale=False,
                hovertemplate=(
                    f"{hover_y_label}: %{{y}}<br>"
                    f"{hover_x_label}: %{{x}}<br>"
                    "operation_has_no_reference"
                    "<extra></extra>"
                ),
            ))

        # Add legend entries only if the corresponding data exists
        if hasattr(self, "_mask_df_resolve") and self._mask_df_resolve.any().any():
            fig.add_trace(go.Scatter(
                x=[None], y=[None],
                mode="markers",
                marker=dict(size=10, color="#2ca02c"),
                name="resolve",
                showlegend=True
            ))
        
        if hasattr(self, "_mask_df_noref") and self._mask_df_noref.any().any():
            fig.add_trace(go.Scatter(
                x=[None], y=[None],
                mode="markers",
                marker=dict(size=10, color="#ffdf00"),
                name="operation_has_no_reference",
                showlegend=True
            ))

        fig.update_yaxes(autorange="reversed")
        fig.update_layout(
            title=title or self.title,
            margin=dict(l=10, r=10, t=40, b=10),
        )
        
        return fig

    def make_clustergram_figure(self, df: pd.DataFrame) -> go.Figure:
        """Create clustergram using dash_bio (fallback to heatmap)."""
        if not _HAS_DASH_BIO:
            return self.make_heatmap(df, title=self.title + " (heatmap fallback)")

        data_array = np.nan_to_num(df.values.astype(float), nan=0.0)
        
        try:
            fig = dashbio.Clustergram(
                data=data_array,
                column_labels=df.columns.tolist(),
                row_labels=df.index.tolist(),
                hidden_labels="row",
                color_threshold={"row": 250, "col": 700},
                width=900, height=700,
            )
            return fig
        except Exception:
            return self.make_heatmap(df, title=self.title + " (clustergram failed)")

    # ============================================================================
    # DASH APPLICATION
    # ============================================================================

    def create_app(self, default_rows: int = 10) -> Dash:
        """Create interactive Dash web application."""
        try:
            self.load_data()
            base_df = self.build_delta_matrix()
            
            if base_df.empty:
                raise ValueError("Empty matrix - check data structure")
            
            df = self.order_columns(base_df)
            all_rows = df.index.tolist()
            clauses_available = sorted(list({c.split("|", 1)[0] for c in df.columns if "|" in c}))

            app = Dash(__name__)

            app.layout = html.Div([
                html.Div([
                    html.Div("Operations"),
                    dcc.Dropdown(
                        id="rows-dd",
                        options=[{"label": r, "value": r} for r in all_rows],
                        value=all_rows[:min(default_rows, len(all_rows))],
                        multi=True,
                        placeholder="Select operation rows…",
                        style={"minWidth": 400},
                    ),
                ], style={"marginBottom": "0.75rem"}),

                html.Div([
                    html.Div("IBC Requirements"),
                    dcc.Dropdown(
                        id="clauses-dd",
                        options=[{"label": c, "value": c} for c in clauses_available],
                        value=clauses_available,
                        multi=True,
                        placeholder="Filter clauses…",
                        style={"minWidth": 400},
                    ),
                ], style={"marginBottom": "0.75rem"}),

                html.Div([
                    html.Div("Column clustering"),
                    dcc.RadioItems(
                        id="cluster-strategy",
                        options=[
                            {"label": "By clause", "value": "by_clause"},
                            {"label": "Global", "value": "global"},
                            {"label": "None", "value": "none"},
                        ],
                        value=self.cluster_strategy,
                        inline=True,
                    ),
                ], style={"marginBottom": "0.75rem"}),

                dcc.Graph(id="matrix-graph"),
            ], style={"maxWidth": 1100, "margin": "0 auto"})

            @app.callback(
                Output("matrix-graph", "figure"),
                Input("rows-dd", "value"),
                Input("clauses-dd", "value"),
                Input("cluster-strategy", "value"),
            )
            def _update(rows, clauses_selected, cluster_strategy):
                try:
                    if clauses_selected:
                        allowed = set(clauses_selected)
                        cols = [c for c in df.columns if c.split("|", 1)[0] in allowed]
                        sub_df = df.loc[:, cols]
                    else:
                        sub_df = df

                    if rows:
                        sub_df = sub_df.loc[rows]

                    old_strategy = self.cluster_strategy
                    self.cluster_strategy = cluster_strategy
                    
                    sub_df = self.order_columns(sub_df)

                    if self.use_dash_bio:
                        fig = self.make_clustergram_figure(sub_df)
                    else:
                        fig = self.make_heatmap(sub_df)
                    
                    return fig
                    
                except Exception as e:
                    return go.Figure().add_annotation(
                        text=f"Error: {str(e)}",
                        xref="paper", yref="paper",
                        x=0.5, y=0.5,
                        showarrow=False
                    )

            return app
            
        except Exception as e:
            print(f"ERROR: {e}")
            raise

# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    
    try:    
        JSON_PATH = os.path.join(
            get_project_root(), "data_from_checks", "res", "revision_tracking.json")

        viz = OperationIssueMatrixViz(
            json_path=JSON_PATH,
            issue_clauses=None,
            issue_keys_map=None,
            title="Δ (percent) to required — operations × issues",
            cluster_strategy="by_clause",
            use_dash_bio=False,
            transpose_axes=False,  # Default: Issues × Operations. Set to False for Operations × Issues
        )

        app = viz.create_app(default_rows=40)
        app.run(debug=True)
        
    except Exception as e:
        print(f"ERROR: {e}")
        raise