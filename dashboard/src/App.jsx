import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, LabelList } from "recharts";
import { T } from "./theme";
import {
  PARAMS, rng, getPrefix, shortKey, buildConditionKey, computeAnalytics,
  computeJaccardMatrix, sortIndicesByConnectivity,
} from "./analytics";
import { Icon, getSolutionMeta, ACTION_COLORS } from "./Icons";
import { DEFAULT_DATA } from "./sampleData";
import DecisionTabNew from "./DecisionTabNew";

// ── Shared UI components ──
const MetricCard = ({ label, value, sub, accent: a = false }) => (
  <div style={{ background: a ? T.accentLight : T.surface, border: `1px solid ${a ? "#c7d7fb" : T.border}`, borderRadius: 8, padding: "7px 12px", minWidth: 120, flex: 1 }}>
    <div style={{ fontSize: 9, textTransform: "uppercase", letterSpacing: "0.1em", color: T.textDim, marginBottom: 2, fontWeight: 600 }}>{label}</div>
    <div style={{ fontSize: 18, fontWeight: 700, color: a ? T.accent : T.textBright }}>{value}</div>
    {sub && <div style={{ fontSize: 9, color: T.textDim, marginTop: 1 }}>{sub}</div>}
  </div>
);

const TabBtn = ({ active: a, children, onClick }) => (
  <button onClick={onClick} style={{
    background: "transparent", color: a ? T.accent : T.textDim, border: "none",
    borderBottom: a ? `2px solid ${T.accent}` : "2px solid transparent",
    padding: "6px 18px", cursor: "pointer", fontSize: 11, fontWeight: 700, transition: "all 0.15s",
  }}>{children}</button>
);

// ── Solution badge with icons ──
function SolutionBadge({ value, compact = false, opsData }) {
  const { action, component } = getSolutionMeta(value, opsData);
  const ac = ACTION_COLORS[action] || T.textDim;
  if (compact) return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
      <Icon type={action} size={12} color={ac} />
      <Icon type={component} size={12} color={T.textDim} />
    </span>
  );
  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 6, background: T.surfaceAlt, borderRadius: 5, padding: "4px 10px 4px 6px", fontSize: 10 }}>
      <Icon type={action} size={14} color={ac} />
      <span style={{ fontWeight: 600, color: ac }}>{action}</span>
      <span style={{ color: T.textDim }}>·</span>
      <Icon type={component} size={14} color={T.text} />
      <span style={{ color: T.text }}>{component}</span>
    </div>
  );
}

// ── HeatmapInteractive (canvas) ──
function HeatmapInteractive({ labels, matrix, normMode = "raw", selection, onCellClick, highlightedIssue, fillRGB = "37,99,235", cellUnit }) {
  const ref = useRef(null);
  const [tip, setTip] = useState(null);
  const n = labels.length;
  const cell = Math.max(18, Math.min(32, 640 / n));
  const lw = Math.min(130, Math.max(70, n * 4));
  const w = lw + n * cell + 30, h = lw + n * cell + 10;
  const mx = normMode === "jaccard" ? 1.0 : Math.max(...matrix.flat(), 1);

  const hitTest = useCallback((e) => {
    if (!ref.current) return null;
    const r = ref.current.getBoundingClientRect();
    const c = Math.floor((e.clientX - r.left - lw) / cell);
    const ro = Math.floor((e.clientY - r.top - lw) / cell);
    if (c >= 0 && c < n && ro >= 0 && ro < n) return { row: ro, col: c };
    return null;
  }, [lw, cell, n]);

  useEffect(() => {
    const cv = ref.current; if (!cv) return;
    const ctx = cv.getContext("2d"), d = window.devicePixelRatio || 1;
    cv.width = w * d; cv.height = h * d;
    ctx.scale(d, d); ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = T.surface; ctx.fillRect(0, 0, w, h);

    const highlightedIdx = highlightedIssue ? labels.indexOf(highlightedIssue) : -1;

    // Pass 1 — cell fills
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const v = matrix[i][j], t = v / mx, x = lw + j * cell, y = lw + i * cell;
      ctx.fillStyle = i === j
        ? `rgba(${fillRGB},${0.06 + t * 0.3})`
        : v > 0 ? `rgba(${fillRGB},${0.03 + t * 0.22})` : T.surfaceAlt;
      ctx.fillRect(x + 1, y + 1, cell - 2, cell - 2);
    }

    // Pass 2 — amber highlight overlay on row + column
    if (highlightedIdx >= 0) {
      ctx.fillStyle = "rgba(245,158,11,0.18)";
      for (let j = 0; j < n; j++)
        ctx.fillRect(lw + j * cell + 1, lw + highlightedIdx * cell + 1, cell - 2, cell - 2);
      for (let i = 0; i < n; i++) if (i !== highlightedIdx)
        ctx.fillRect(lw + highlightedIdx * cell + 1, lw + i * cell + 1, cell - 2, cell - 2);
    }

    // Pass 3 — cell value text
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const v = matrix[i][j], t = v / mx, x = lw + j * cell, y = lw + i * cell;
      if (v > 0 && cell > 16) {
        ctx.fillStyle = t > 0.5 ? T.text : T.textDim;
        ctx.font = `${Math.min(10, cell * 0.38)}px system-ui`;
        ctx.fillText(normMode === "jaccard" ? v.toFixed(2) : String(v), x + cell / 2, y + cell / 2);
      }
    }

    // Pass 4 — selection border
    if (selection) {
      ctx.strokeStyle = T.accent;
      ctx.lineWidth = 2;
      [[selection.i, selection.j], [selection.j, selection.i]].forEach(([ri, ci]) => {
        if (ri < n && ci < n) ctx.strokeRect(lw + ci * cell + 1, lw + ri * cell + 1, cell - 2, cell - 2);
      });
    }

    // Pass 5 — axis labels
    ctx.fillStyle = "#71717a";
    ctx.font = `${Math.min(8, cell * 0.36)}px system-ui`;
    ctx.textAlign = "right"; ctx.textBaseline = "middle";
    for (let i = 0; i < n; i++) ctx.fillText(shortKey(labels[i]), lw - 4, lw + i * cell + cell / 2);
    for (let j = 0; j < n; j++) {
      ctx.save();
      ctx.translate(lw + j * cell + cell / 2, lw - 4);
      ctx.rotate(-Math.PI / 3); ctx.textAlign = "left";
      ctx.fillText(shortKey(labels[j]), 0, 0); ctx.restore();
    }
  }, [labels, matrix, n, cell, w, h, mx, selection, highlightedIssue, normMode]);

  return (
    <div style={{ overflowX: "auto" }}>
      <canvas ref={ref} style={{ width: w, height: h, display: "block", cursor: "pointer" }}
        onMouseMove={e => {
          const hit = hitTest(e);
          if (hit) setTip({ x: e.clientX, y: e.clientY, ...hit, val: matrix[hit.row][hit.col] });
          else setTip(null);
        }}
        onMouseLeave={() => setTip(null)}
        onClick={e => { const hit = hitTest(e); if (hit) onCellClick?.(hit.row, hit.col); }}
      />
      {tip && (
        <div style={{
          position: "fixed", left: tip.x + 12, top: tip.y - 40,
          background: T.surface, border: `1px solid ${T.border}`, borderRadius: 6,
          padding: "6px 10px", fontSize: 11, color: T.text,
          boxShadow: "0 4px 12px rgba(0,0,0,0.1)", pointerEvents: "none", zIndex: 999, whiteSpace: "nowrap",
        }}>
          <b style={{ color: T.accent }}>
            {normMode === "jaccard" ? tip.val.toFixed(2) : tip.val}
          </b>
          {cellUnit ? ` ${cellUnit}` : (tip.row === tip.col ? " solutions" : " shared")}
          {" · "}{shortKey(labels[tip.row])}
          {tip.row !== tip.col ? ` & ${shortKey(labels[tip.col])}` : ""}
        </div>
      )}
    </div>
  );
}

// ── Color scale legend ──
function ColorScaleLegend({ normMode, max, fillRGB = "37,99,235", suffix = "shared" }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8 }}>
      <span style={{ fontSize: 9, color: T.textDim }}>0</span>
      <div style={{
        width: 160, height: 10, borderRadius: 3,
        background: `linear-gradient(90deg, rgba(${fillRGB},0.05), rgba(${fillRGB},0.8))`,
      }} />
      <span style={{ fontSize: 9, color: T.textDim }}>
        {normMode === "jaccard" ? "1.0 (Jaccard)" : `${max} (${suffix})`}
      </span>
    </div>
  );
}

// ── Cell detail panel ──
function CellDetailPanel({ labels, selection, analytics, opsData, onClose, onNavigateToDecision }) {
  if (!selection) return null;
  const keyI = labels[selection.i];
  const keyJ = labels[selection.j];
  const isDiagonal = selection.i === selection.j;
  const solsI = useMemo(() => new Set(analytics.allSolutions[keyI] || []), [analytics, keyI]);
  const solsJ = useMemo(() => isDiagonal ? null : new Set(analytics.allSolutions[keyJ] || []), [analytics, keyJ, isDiagonal]);
  const shared = useMemo(() => isDiagonal ? [...solsI] : [...solsI].filter(s => solsJ.has(s)), [solsI, solsJ, isDiagonal]);

  return (
    <div style={{
      width: 280, flexShrink: 0, background: T.surface, borderRadius: 8,
      border: `1px solid ${T.border}`, padding: 12, overflowY: "auto", maxHeight: 520,
    }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 10 }}>
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: T.textBright, wordBreak: "break-all", lineHeight: 1.4 }}>
            {isDiagonal ? shortKey(keyI) : `${shortKey(keyI)} × ${shortKey(keyJ)}`}
          </div>
          <div style={{ fontSize: 9, color: T.textDim, marginTop: 2 }}>
            {isDiagonal ? `${shared.length} total solutions` : `${shared.length} shared solutions`}
          </div>
        </div>
        <button onClick={onClose} style={{ background: "transparent", border: "none", color: T.textDim, cursor: "pointer", fontSize: 15, padding: 0, lineHeight: 1 }}>✕</button>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 3, marginBottom: 10 }}>
        {shared.slice(0, 30).map(sol => {
          const covCount = (analytics.valToKeys[sol] || []).length;
          return (
            <div key={sol} style={{ display: "flex", alignItems: "center", gap: 6, background: T.surfaceAlt, borderRadius: 4, padding: "4px 8px" }}>
              <SolutionBadge value={sol} compact opsData={opsData} />
              <span style={{ fontSize: 10, color: T.text, flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{sol}</span>
              {covCount > 1 && <span style={{ fontSize: 8, color: T.accent, flexShrink: 0 }}>×{covCount}</span>}
            </div>
          );
        })}
        {shared.length > 30 && (
          <div style={{ fontSize: 9, color: T.textDim, textAlign: "center", padding: "4px 0" }}>+{shared.length - 30} more</div>
        )}
        {shared.length === 0 && (
          <div style={{ fontSize: 10, color: T.textDim, fontStyle: "italic", padding: "8px 0" }}>No shared solutions</div>
        )}
      </div>

      {!isDiagonal && onNavigateToDecision && (
        <button
          onClick={() => onNavigateToDecision(keyI, keyJ)}
          style={{
            width: "100%", background: T.accentLight, border: "1px solid #c7d7fb",
            borderRadius: 4, padding: "6px 0", color: T.accent, fontSize: 10,
            cursor: "pointer", fontWeight: 600,
          }}
        >Open in Decision tab ↗</button>
      )}
    </div>
  );
}

// ── Correlation tab panel ──
function CorrelationTabPanel({
  analytics, opsData,
  sortMode, onSortModeChange,
  normMode, onNormModeChange,
  selection, onSelectionChange,
  highlightedIssue, onClearHighlight,
  onNavigateToDecision,
  conflictMatrix,
}) {
  const sortedIndices = useMemo(() => {
    if (!analytics) return [];
    if (sortMode === "connectivity") return sortIndicesByConnectivity(analytics.orderedKeys, analytics.heatmap.matrix);
    return analytics.orderedKeys.map((_, i) => i);
  }, [analytics, sortMode]);

  const displayLabels = useMemo(() =>
    sortedIndices.map(i => analytics.orderedKeys[i]), [sortedIndices, analytics]);

  const displayMatrix = useMemo(() => {
    const base = normMode === "jaccard"
      ? computeJaccardMatrix(analytics.orderedKeys, analytics.heatmap.matrix, analytics.allSolutions)
      : analytics.heatmap.matrix;
    return sortedIndices.map(i => sortedIndices.map(j => base[i][j]));
  }, [sortedIndices, normMode, analytics]);

  const maxVal = useMemo(() =>
    normMode === "jaccard" ? 1.0 : Math.max(...analytics.heatmap.matrix.flat(), 1),
  [normMode, analytics]);

  const displayConflictMatrix = useMemo(() => {
    if (!conflictMatrix) return null;
    return sortedIndices.map(i => sortedIndices.map(j => conflictMatrix[i][j]));
  }, [sortedIndices, conflictMatrix]);

  const bBase = { background: "transparent", border: `1px solid ${T.border}`, borderRadius: 4, padding: "3px 10px", fontSize: 10, cursor: "pointer", fontWeight: 600, color: T.text };
  const bActive = { ...bBase, background: T.accentLight, border: "1px solid #c7d7fb", color: T.accent };

  return (
    <div>
      <div style={{ fontSize: 11, fontWeight: 700, color: T.textBright, marginBottom: 8 }}>Shared Solution Map for Compliance Issues</div>

      {/* Toolbar */}
      <div style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 10, flexWrap: "wrap" }}>
        <span style={{ fontSize: 9, color: T.textDim, textTransform: "uppercase", letterSpacing: "0.08em" }}>Sort</span>
        {[["alpha", "Alphabetical"], ["connectivity", "By Connectivity"]].map(([mode, label]) => (
          <button key={mode} onClick={() => { onSortModeChange(mode); onSelectionChange(null); }} style={sortMode === mode ? bActive : bBase}>{label}</button>
        ))}
        <div style={{ width: 1, height: 16, background: T.border }} />
        <span style={{ fontSize: 9, color: T.textDim, textTransform: "uppercase", letterSpacing: "0.08em" }}>Scale</span>
        {[["raw", "Raw Count"], ["jaccard", "Jaccard"]].map(([mode, label]) => (
          <button key={mode} onClick={() => onNormModeChange(mode)} style={normMode === mode ? bActive : bBase}>{label}</button>
        ))}
        {selection && (
          <button onClick={() => onSelectionChange(null)} style={{ ...bBase, color: T.textDim }}>✕ Clear</button>
        )}
        {highlightedIssue && (
          <button onClick={onClearHighlight} style={{ ...bBase, color: T.amber, borderColor: T.amber }}>✕ Highlight</button>
        )}
      </div>

      {/* Heatmap + side panel */}
      <div style={{ background: T.surface, borderRadius: 8, border: `1px solid ${T.border}`, padding: 12 }}>
        <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
          <div>
            <HeatmapInteractive
              labels={displayLabels}
              matrix={displayMatrix}
              normMode={normMode}
              selection={selection}
              onCellClick={(row, col) => onSelectionChange({ i: row, j: col })}
              highlightedIssue={highlightedIssue}
              fillRGB="22,163,74"
            />
            <ColorScaleLegend normMode={normMode} max={maxVal} fillRGB="22,163,74" />
          </div>
          {selection && (
            <CellDetailPanel
              labels={displayLabels}
              selection={selection}
              analytics={analytics}
              opsData={opsData}
              onClose={() => onSelectionChange(null)}
              onNavigateToDecision={onNavigateToDecision}
            />
          )}
        </div>
      </div>

      {/* Conflicted Solution Map */}
      {displayConflictMatrix && (
        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: T.textBright, marginBottom: 8 }}>Conflicted Solution Map for Compliance Issues</div>
          <div style={{ background: T.surface, borderRadius: 8, border: `1px solid ${T.border}`, padding: 12 }}>
            <HeatmapInteractive
              labels={displayLabels}
              matrix={displayConflictMatrix}
              normMode="raw"
              fillRGB="220,38,38"
              cellUnit="conflicts"
              highlightedIssue={highlightedIssue}
            />
            <ColorScaleLegend
              normMode="raw"
              max={Math.max(...displayConflictMatrix.flat(), 1)}
              fillRGB="220,38,38"
              suffix="conflicts"
            />
          </div>
        </div>
      )}
    </div>
  );
}

// ── Chart tooltips ──
const IssueTip = ({ active, payload, prefixColorMap }) => {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  const col = prefixColorMap?.[d.prefix] || T.accent;
  return (
    <div style={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 4, padding: "2px 3px", fontSize: 8, boxShadow: "0 2px 6px rgba(0,0,0,0.08)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 4, marginBottom: 1 }}>
        <span style={{ width: 6, height: 6, borderRadius: 1, background: col }} />
        <span style={{ fontWeight: 600 }}>{d.prefix}</span>
      </div>
      <div style={{ color: T.textDim, fontSize: 8, marginBottom: 1 }}>{d.key}</div>
      <div>Solutions: <b>{d.n_solutions}</b></div>
    </div>
  );
};

// ══════════════════════════════════════════════════════════════
// MAIN APP
// ══════════════════════════════════════════════════════════════
export default function App() {
  const [allData, setAllData] = useState(DEFAULT_DATA);
  const [opsData, setOpsData] = useState(null);
  const [conflictsData, setConflictsData] = useState(null);
  const [params, setParams] = useState(Object.fromEntries(PARAMS.map(p => [p.key, p.default])));
  const [tab, setTab] = useState("general");
  const [expandedVals, setExpandedVals] = useState(new Set());
  const [perfFilter, setPerfFilter] = useState("");
  const [perfSort, setPerfSort] = useState("count");
  const [perfDir, setPerfDir] = useState("desc");
  const fileRef = useRef(null);

  // ── Correlation tab state ──
  const [heatmapSortMode, setHeatmapSortMode] = useState("alpha");
  const [heatmapNormMode, setHeatmapNormMode] = useState("raw");
  const [correlationSelection, setCorrelationSelection] = useState(null);
  const [highlightedIssue, setHighlightedIssue] = useState(null);

  useEffect(() => {
    fetch("/data/operations_summary.json")
      .then(r => r.json())
      .then(setOpsData)
      .catch(() => {});
    fetch("/data/conflicts_summary.json")
      .then(r => r.json())
      .then(setConflictsData)
      .catch(() => {});
  }, []);

  // ── Cross-tab navigation ──
  const navigateToCorrelation = useCallback((issueKey) => {
    setHighlightedIssue(issueKey);
    setTab("combination");
  }, []);

  const navigateToDecision = useCallback((keyI, keyJ) => {
    setHighlightedIssue(keyJ ? [keyI, keyJ] : keyI);
    setTab("decision_new");
  }, []);

  const condKey = useMemo(() => buildConditionKey(params), [params]);
  const condData = allData[condKey] || null;
  const avKeys = useMemo(() => Object.keys(allData), [allData]);

  const avPV = useMemo(() => {
    const r = {};
    for (const p of PARAMS) {
      r[p.key] = new Set();
      for (const k of avKeys) {
        const rx = p.key === "IBC" ? /^IBC(\d+)/ : new RegExp(`${p.key}(\\d+)`);
        const m = k.match(rx);
        if (m) r[p.key].add(parseInt(m[1]));
      }
    }
    return r;
  }, [avKeys]);

  const analytics = useMemo(() => condData ? computeAnalytics(condData) : null, [condData]);

  const conflictMatrix = useMemo(() => {
    if (!analytics || !conflictsData) return null;
    const { orderedKeys, allSolutions } = analytics;
    return orderedKeys.map(ki =>
      orderedKeys.map(kj => {
        const solsJ = new Set(allSolutions[kj] || []);
        let count = 0;
        for (const sa of (allSolutions[ki] || [])) {
          for (const sc of (conflictsData[sa] || [])) {
            if (solsJ.has(sc)) count++;
          }
        }
        return count;
      })
    );
  }, [analytics, conflictsData]);

  const conflictedCount = useMemo(() => {
    if (!analytics || !conflictsData) return null;
    const valsInCond = analytics.allValsSet;
    let count = 0;
    for (const s of valsInCond) {
      if ((conflictsData[s] || []).some(c => valsInCond.has(c))) count++;
    }
    return count;
  }, [analytics, conflictsData]);

  const onFile = useCallback(e => {
    const f = e.target.files?.[0]; if (!f) return;
    const r = new FileReader();
    r.onload = ev => {
      try {
        const d = JSON.parse(ev.target.result);
        setAllData(d);
        const fk = Object.keys(d)[0];
        if (fk) {
          const np = { ...params };
          for (const p of PARAMS) {
            const rx = p.key === "IBC" ? /^IBC(\d+)/ : new RegExp(`${p.key}(\\d+)`);
            const m = fk.match(rx);
            if (m) np[p.key] = parseInt(m[1]);
          }
          setParams(np);
        }
      } catch (err) { alert("JSON error: " + err.message); }
    };
    r.readAsText(f);
  }, [params]);

  const setP = (k, v) => setParams(p => ({ ...p, [k]: v }));
  const toggleExpand = v => setExpandedVals(p => { const n = new Set(p); if (n.has(v)) n.delete(v); else n.add(v); return n; });

  // Performance data — enriched with filtered conflict counts
  const perfData = useMemo(() => {
    if (!analytics) return [];
    const valsInCondition = analytics.allValsSet;
    let r = analytics.sharedSolutions.map(row => {
      const allConflicts = conflictsData?.[row.value] || [];
      const filteredConflicts = allConflicts.filter(id => valsInCondition.has(id));
      return { ...row, conflictIds: filteredConflicts, conflictCount: filteredConflicts.length };
    });
    if (perfFilter) r = r.filter(x =>
      x.value.toLowerCase().includes(perfFilter.toLowerCase()) ||
      x.keys.some(k => k.toLowerCase().includes(perfFilter.toLowerCase()))
    );
    return [...r].sort((a, b) => {
      if (perfSort === "value")
        return perfDir === "desc" ? b.value.localeCompare(a.value) : a.value.localeCompare(b.value);
      if (perfSort === "conflicts")
        return perfDir === "desc" ? b.conflictCount - a.conflictCount : a.conflictCount - b.conflictCount;
      return perfDir === "desc" ? b.count - a.count : a.count - b.count;
    });
  }, [analytics, conflictsData, perfFilter, perfSort, perfDir]);

  const distData = useMemo(() => analytics ? [...analytics.freq].map(f => ({ ...f, label: shortKey(f.key) })) : [], [analytics]);

  // Shared styles
  const hs = { padding: "6px 10px", textAlign: "left", fontSize: 9, textTransform: "uppercase", letterSpacing: "0.08em", color: T.textDim, borderBottom: `1px solid ${T.border}`, cursor: "pointer", userSelect: "none", fontWeight: 600 };
  const cs2 = { padding: "8px 10px", fontSize: 11, borderBottom: `1px solid ${T.border}`, verticalAlign: "top" };
  const ss = { background: T.surface, color: T.textBright, border: `1px solid ${T.border}`, borderRadius: 4, padding: "4px 6px", fontSize: 12, fontWeight: 600, cursor: "pointer", outline: "none", minWidth: 38, textAlign: "center" };

  return (
    <div style={{ minHeight: "100vh", background: T.bg, color: T.text, fontFamily: "'Segoe UI', system-ui, -apple-system, sans-serif", display: "flex", flexDirection: "column" }}>

      {/* ── Header ── */}
      <div style={{ background: T.surface, borderBottom: `1px solid ${T.border}`, padding: "5px 24px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ fontSize: 16, fontWeight: 800, color: T.accentDim }}>
          Design Alteration Selector for Code Compliance
        </div>
        {analytics && (
          <div style={{ display: "flex", gap: 16, fontSize: 11, color: T.textDim }}>
            <span><b style={{ color: T.textBright }}>{analytics.summary.count_keys}</b> issues</span>
            <span><b style={{ color: T.textBright }}>{analytics.summary.total_unique_values}</b> solutions</span>
          </div>
        )}
      </div>

      {/* ── Tabs ── */}
      <div style={{ display: "flex", gap: 0, padding: "0 24px", borderBottom: `1px solid ${T.border}`, background: T.surface }}>
        {[["general", "General"], ["performance", "Performance"], ["combination", "Correlation"], ["decision_new", "Decision-Making"]].map(([id, l]) => (
          <TabBtn key={id} active={tab === id} onClick={() => setTab(id)}>{l}</TabBtn>
        ))}
      </div>

      {/* ── Content ── */}
      <div style={{ padding: "8px 24px", flex: 1, maxWidth: tab === "decision_new" ? "none" : 960, width: "100%", margin: "0 auto" }}>
        {!condData ? (
          <div style={{ textAlign: "center", padding: "48px 20px" }}>
            <div style={{ fontSize: 36, marginBottom: 12, color: T.textDim }}>?</div>
            <div style={{ fontSize: 13, color: T.textDim, marginBottom: 6 }}>
              No data for <b style={{ color: T.rose }}>{condKey}</b>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, justifyContent: "center", marginTop: 12 }}>
              {avKeys.map(k => (
                <button key={k} onClick={() => {
                  const np = { ...params };
                  for (const p of PARAMS) {
                    const rx = p.key === "IBC" ? /^IBC(\d+)/ : new RegExp(`${p.key}(\\d+)`);
                    const m = k.match(rx); if (m) np[p.key] = parseInt(m[1]);
                  }
                  setParams(np);
                }} style={{ background: T.accentLight, border: "1px solid #c7d7fb", borderRadius: 4, padding: "4px 10px", color: T.accent, fontSize: 10, cursor: "pointer", fontWeight: 600 }}>
                  {k}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {/* ═══ GENERAL ═══ */}
            {tab === "general" && analytics && (
              <div>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 10, marginTop: 4 }}>
                  <MetricCard label="Compliance Issues" value={analytics.summary.count_keys} accent />
                  <MetricCard label="Samples" value={analytics.summary.count_samples} />
                  <MetricCard label="Total Solutions" value={analytics.summary.total_unique_values} accent />
                  <MetricCard label="Shared Solutions" value={analytics.summary.total_shared_values} sub="in 2+ issues" />
                </div>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 0 }}>
                  <MetricCard label="Max / Issue" value={analytics.summary.max_solutions_per_key} accent />
                  <MetricCard label="Min / Issue" value={analytics.summary.min_solutions_per_key} />
                  <MetricCard label="Avg / Issue" value={analytics.summary.avg_solutions_per_key} />
                  <MetricCard label="Conflicted Solutions" value={conflictedCount ?? "—"} />
                </div>
                <div style={{ fontSize: 11, fontWeight: 700, color: T.textBright, marginBottom: 4, marginTop: 4 }}>Solutions per Compliance Issue</div>
                <div style={{ background: T.surface, borderRadius: 8, border: `1px solid ${T.border}`, padding: "8px 12px 4px" }}>
                  <ResponsiveContainer width="100%" height={170}>
                    <BarChart data={distData} margin={{ top: 14, right: 8, bottom: 4, left: 8 }}>
                      <XAxis dataKey="label" tick={{ fill: T.textDim, fontSize: 7 }} axisLine={{ stroke: T.border }} interval={0} angle={-50} textAnchor="end" height={70} />
                      <YAxis tick={{ fill: T.textDim, fontSize: 9 }} axisLine={{ stroke: T.border }} tickLine={false} width={30} />
                      <Tooltip content={<IssueTip prefixColorMap={analytics.prefixColorMap} />} cursor={{ fill: "#e4e4e722" }} />
                      <Bar dataKey="n_solutions" radius={[3, 3, 0, 0]}>
                        {distData.map((d, i) => <Cell key={i} fill={analytics.prefixColorMap[d.prefix] || T.accent} />)}
                        <LabelList dataKey="n_solutions" position="top" style={{ fill: T.textBright, fontSize: 8, fontWeight: 700 }} />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 4, justifyContent: "center", marginTop: 2, padding: "4px 0 2px", borderTop: `1px solid ${T.border}` }}>
                    {analytics.prefixes.map(p => (
                      <span key={p} style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 11, color: T.text, padding: "4px 12px", background: T.surfaceAlt, borderRadius: 4, fontWeight: 500 }}>
                        <span style={{ width: 12, height: 12, borderRadius: 3, background: analytics.prefixColorMap[p] }} />
                        {p}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* ═══ PERFORMANCE ═══ */}
            {tab === "performance" && analytics && (
              <div>
                <div style={{ fontSize: 11, fontWeight: 700, color: T.textBright, marginBottom: 2 }}>Shared Solutions across Compliance Issues</div>
                <div style={{ fontSize: 10, color: T.textDim, marginBottom: 12 }}>Click a row to expand. Icons show operation type and component category.</div>
                <div style={{ display: "flex", gap: 10, marginBottom: 12, alignItems: "center" }}>
                  <input placeholder="Filter..." value={perfFilter} onChange={e => setPerfFilter(e.target.value)}
                    style={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 6, padding: "6px 12px", color: T.text, fontSize: 11, width: 240, outline: "none" }} />
                  <span style={{ fontSize: 10, color: T.textDim }}>{perfData.length} solutions</span>
                </div>
                <div style={{ background: T.surface, borderRadius: 8, border: `1px solid ${T.border}`, overflow: "hidden" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", tableLayout: "fixed" }}>
                    <colgroup>
                      <col style={{ width: 28 }} />
                      <col style={{ width: "33%" }} />
                      <col style={{ width: "22.33%" }} />
                      <col style={{ width: "22.33%" }} />
                      <col style={{ width: "22.33%" }} />
                    </colgroup>
                    <thead><tr>
                      <th style={{ ...hs, width: 28 }} />
                      <th style={hs} onClick={() => { setPerfSort("value"); setPerfDir(d => d === "desc" ? "asc" : "desc"); }}>
                        SOLUTION {perfSort === "value" ? (perfDir === "desc" ? "↓" : "↑") : ""}
                      </th>
                      <th style={hs} onClick={() => { setPerfSort("count"); setPerfDir(d => d === "desc" ? "asc" : "desc"); }}>
                        RESOLVABLE ISSUES {perfSort === "count" ? (perfDir === "desc" ? "↓" : "↑") : ""}
                      </th>
                      <th style={hs}>DETAILS</th>
                      <th style={hs} onClick={() => { setPerfSort("conflicts"); setPerfDir(d => d === "desc" ? "asc" : "desc"); }}>
                        CONFLICTED SOLUTIONS {perfSort === "conflicts" ? (perfDir === "desc" ? "↓" : "↑") : ""}
                      </th>
                    </tr></thead>
                    <tbody>
                      {perfData.map(row => {
                        const isExp = expandedVals.has(row.value);
                        const conflictColor = row.conflictCount >= 5 ? T.rose : row.conflictCount >= 2 ? "#d97706" : row.conflictCount >= 1 ? T.textDim : T.textDim;
                        return (
                          <tr key={row.value} style={{ cursor: "pointer", transition: "background 0.1s" }}
                            onClick={() => toggleExpand(row.value)}
                            onMouseEnter={e => e.currentTarget.style.background = T.surfaceAlt}
                            onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                            <td style={cs2}>
                              <span style={{ fontSize: 9, color: T.textDim, display: "inline-block", transform: isExp ? "rotate(90deg)" : "rotate(0deg)", transition: "transform 0.15s" }}>▶</span>
                            </td>
                            <td style={cs2}>
                              <div style={{ color: T.textBright, fontWeight: 600, fontSize: 12 }}>{row.value}</div>
                              {isExp && (
                                <div style={{ marginTop: 6 }}>
                                  {row.keys.map(k => {
                                    const px = getPrefix(k);
                                    const col = analytics.prefixColorMap[px] || T.textDim;
                                    return (
                                      <div key={k} style={{ display: "flex", alignItems: "center", gap: 5, marginBottom: 3, fontSize: 10 }}>
                                        <span style={{ width: 6, height: 6, borderRadius: 1, background: col, flexShrink: 0 }} />
                                        <span style={{ color: col, fontWeight: 600 }}>{px}</span>
                                        <span style={{ color: T.textDim, wordBreak: "break-all" }}>{k}</span>
                                      </div>
                                    );
                                  })}
                                </div>
                              )}
                            </td>
                            <td style={cs2}>
                              <span style={{ color: row.count >= 4 ? T.accent : row.count >= 2 ? T.teal : T.textDim, fontWeight: 700, fontSize: 13 }}>
                                {row.count}
                              </span>
                              <span style={{ color: T.textDim, fontSize: 9, marginLeft: 3 }}>/{analytics.summary.count_keys}</span>
                            </td>
                            <td style={cs2}>
                              {isExp
                                ? <SolutionBadge value={row.value} opsData={opsData} />
                                : <span style={{ display: "inline-flex", alignItems: "center", gap: 4, color: T.textDim, fontSize: 10 }}>
                                    <SolutionBadge value={row.value} compact opsData={opsData} />
                                    <span style={{ fontStyle: "italic" }}>expand</span>
                                  </span>
                              }
                            </td>
                            <td style={{ ...cs2, verticalAlign: "top" }}>
                              {row.conflictCount > 0 ? (
                                <>
                                  <span style={{ color: conflictColor, fontWeight: 700, fontSize: 13 }}>{row.conflictCount}</span>
                                  {isExp && (
                                    <div style={{ marginTop: 5 }}>
                                      {row.conflictIds.map(id => (
                                        <div key={id} style={{ display: "flex", alignItems: "center", gap: 4, marginBottom: 3 }}>
                                          <span style={{ width: 4, height: 4, borderRadius: "50%", background: conflictColor, flexShrink: 0 }} />
                                          <span style={{ fontFamily: "monospace", fontSize: 10, color: T.textDim }}>{id}</span>
                                          <SolutionBadge value={id} compact opsData={opsData} />
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </>
                              ) : (
                                <span style={{ color: T.textDim, fontSize: 10 }}>—</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* ═══ CORRELATION ═══ */}
            {tab === "combination" && analytics && (
              <CorrelationTabPanel
                analytics={analytics}
                opsData={opsData}
                sortMode={heatmapSortMode}
                onSortModeChange={setHeatmapSortMode}
                normMode={heatmapNormMode}
                onNormModeChange={setHeatmapNormMode}
                selection={correlationSelection}
                onSelectionChange={setCorrelationSelection}
                highlightedIssue={Array.isArray(highlightedIssue) ? highlightedIssue[0] : highlightedIssue}
                onClearHighlight={() => setHighlightedIssue(null)}
                onNavigateToDecision={navigateToDecision}
                conflictMatrix={conflictMatrix}
              />
            )}

            {/* ═══ DECISION-MAKING ═══ */}
            {tab === "decision_new" && analytics && (
              <DecisionTabNew
                analytics={analytics}
                opsData={opsData}
                conflictsData={conflictsData}
                highlightedIssues={highlightedIssue}
                onClearHighlight={() => setHighlightedIssue(null)}
                onNavigateToCorrelation={navigateToCorrelation}
              />
            )}
          </>
        )}
      </div>

      {/* ── Bottom bar: parameter selector ── */}
      <div style={{ borderTop: `1px solid ${T.border}`, background: T.surface, padding: "4px 24px", marginTop: "auto" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "nowrap", overflowX: "auto", maxWidth: 960, margin: "0 auto" }}>
          <div style={{ width: 7, height: 7, borderRadius: "50%", background: condData ? T.emerald : T.rose, flexShrink: 0 }} />
          {PARAMS.map(p => {
            const av = avPV[p.key] || new Set();
            return (
              <div key={p.key} style={{ display: "flex", alignItems: "center", gap: 2, flexShrink: 0 }}>
                <span style={{ fontSize: 9, color: T.textDim }}>{p.label}</span>
                <select value={params[p.key]} onChange={e => setP(p.key, parseInt(e.target.value))}
                  style={{ ...ss, borderColor: av.has(params[p.key]) ? "#93c5fd" : T.border, color: av.has(params[p.key]) ? T.accent : T.textDim }}>
                  {rng(p.min, p.max).map(v => (
                    <option key={v} value={v} style={{ color: av.has(v) ? T.textBright : T.textDim }}>
                      {v}{av.has(v) ? "" : " ·"}
                    </option>
                  ))}
                </select>
              </div>
            );
          })}
          <div style={{ width: 1, height: 16, background: T.border, flexShrink: 0, margin: "0 4px" }} />
          <span style={{ fontSize: 9, color: condData ? T.textDim : T.rose, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", flex: 1 }}>{condKey}</span>
          <button onClick={() => fileRef.current?.click()} style={{
            background: T.accentLight, border: "1px solid #c7d7fb", borderRadius: 4,
            padding: "3px 10px", color: T.accent, fontSize: 9, cursor: "pointer",
            fontWeight: 600, whiteSpace: "nowrap", flexShrink: 0,
          }}>LOAD JSON</button>
          <input ref={fileRef} type="file" accept=".json" onChange={onFile} style={{ display: "none" }} />
        </div>
      </div>
    </div>
  );
}
