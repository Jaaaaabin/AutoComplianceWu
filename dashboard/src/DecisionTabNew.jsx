import { useState, useMemo, useCallback, useEffect } from "react";
import { T } from "./theme";
import { getPrefix, shortKey, greedySuggest } from "./analytics";
import { Icon, getSolutionMeta, ACTION_COLORS } from "./Icons";

const CARD_WIDTH = 220;
const MAX_VISIBLE = 4;

// ── Prefix group header ──
function PrefixGroupHeader({ prefix, totalKeys, resolvedCount, isCollapsed, onToggle, prefixColor }) {
  return (
    <div onClick={onToggle} style={{
      display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 8px",
      background: T.surfaceAlt, borderRadius: 4, cursor: "pointer",
      border: `1px solid ${T.border}`, marginBottom: 4, userSelect: "none",
    }}>
      <span style={{ width: 8, height: 8, borderRadius: 2, background: prefixColor, flexShrink: 0 }} />
      <span style={{ fontSize: 10, fontWeight: 700, color: T.textBright }}>{prefix}</span>
      <span style={{ fontSize: 9, color: T.textDim }}>{resolvedCount}/{totalKeys} resolved</span>
      <span style={{ fontSize: 9, color: T.textDim }}>{isCollapsed ? "▶" : "▼"}</span>
    </div>
  );
}

// ── Conflict graph panel (SVG circular layout) ──
function ConflictGraphPanel({ chosenValues, conflictsData, opsData, onClose }) {
  const nodes = Array.from(chosenValues);
  const n = nodes.length;
  const size = 260;
  const cx = size / 2, cy = size / 2;
  const R = n <= 1 ? 0 : Math.min(90, (size - 60) / 2);

  const positions = nodes.map((_, i) => ({
    x: n === 1 ? cx : cx + R * Math.cos((2 * Math.PI * i / n) - Math.PI / 2),
    y: n === 1 ? cy : cy + R * Math.sin((2 * Math.PI * i / n) - Math.PI / 2),
  }));

  const edges = [];
  for (let i = 0; i < n; i++)
    for (let j = i + 1; j < n; j++)
      if ((conflictsData?.[nodes[i]] || []).includes(nodes[j]))
        edges.push([i, j]);

  return (
    <div style={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 8, padding: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <span style={{ fontSize: 10, fontWeight: 700, color: T.textBright }}>
          Conflict Graph
          {edges.length > 0
            ? <span style={{ color: T.rose, marginLeft: 6 }}>{edges.length} conflict{edges.length !== 1 ? "s" : ""}</span>
            : <span style={{ color: T.emerald, marginLeft: 6 }}>✓ no conflicts</span>
          }
        </span>
        <button onClick={onClose} style={{ background: "transparent", border: "none", color: T.textDim, cursor: "pointer", fontSize: 13 }}>✕</button>
      </div>
      {n === 0 ? (
        <div style={{ fontSize: 10, color: T.textDim, padding: "8px 0" }}>No solutions selected yet.</div>
      ) : (
        <svg width={size} height={size} style={{ display: "block" }}>
          {edges.map(([i, j], idx) => (
            <line key={idx}
              x1={positions[i].x} y1={positions[i].y}
              x2={positions[j].x} y2={positions[j].y}
              stroke={T.rose} strokeWidth="1.5" strokeOpacity="0.55" />
          ))}
          {nodes.map((sol, i) => {
            const { action } = getSolutionMeta(sol, opsData);
            const ac = ACTION_COLORS[action] || T.textDim;
            const hasConflict = edges.some(([a, b]) => a === i || b === i);
            return (
              <g key={sol}>
                <circle cx={positions[i].x} cy={positions[i].y} r={10}
                  fill={T.accentLight} stroke={hasConflict ? T.rose : ac} strokeWidth="1.5" />
                <text x={positions[i].x} y={positions[i].y + 1}
                  textAnchor="middle" dominantBaseline="middle"
                  fontSize="5" fill={T.text} style={{ pointerEvents: "none" }}>
                  {sol.slice(0, 5)}
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}

// ── Solution detail modal ──
function SolutionDetailModal({ solution, opsData, analytics, conflictsData, chosenValues, onClose, onHighlightRoom }) {
  const { action, component } = getSolutionMeta(solution, opsData);
  const ac = ACTION_COLORS[action] || T.textDim;
  const coversKeys = analytics.valToKeys[solution] || [];
  const allConflicts = conflictsData?.[solution] || [];
  const conflictsWithChosen = allConflicts.filter(id => chosenValues.has(id));
  const inConfigConflicts = allConflicts.filter(id => analytics.allValsSet.has(id));
  const refRoomId = opsData?.[solution]?.params?.ref_room_id || null;

  return (
    <div
      onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.38)", zIndex: 1000, display: "flex", alignItems: "center", justifyContent: "center" }}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{ background: T.surface, borderRadius: 10, padding: 20, width: 420, maxHeight: "80vh", overflowY: "auto", boxShadow: "0 8px 32px rgba(0,0,0,0.18)" }}
      >
        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 700, color: T.textBright, wordBreak: "break-all" }}>{solution}</div>
            <div style={{ fontSize: 10, color: T.textDim, marginTop: 2 }}>Solution Detail</div>
          </div>
          <button onClick={onClose} style={{ background: "transparent", border: "none", cursor: "pointer", color: T.textDim, fontSize: 16, padding: 0 }}>✕</button>
        </div>

        {/* Operation */}
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontSize: 9, textTransform: "uppercase", color: T.textDim, marginBottom: 6, letterSpacing: "0.08em" }}>Operation</div>
          <div style={{ display: "flex", gap: 8 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4, background: T.surfaceAlt, padding: "4px 8px", borderRadius: 4 }}>
              <Icon type={action} size={12} color={ac} />
              <span style={{ fontSize: 10, color: ac, fontWeight: 600 }}>{action}</span>
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4, background: T.surfaceAlt, padding: "4px 8px", borderRadius: 4 }}>
              <Icon type={component} size={12} color={T.text} />
              <span style={{ fontSize: 10, color: T.text }}>{component}</span>
            </span>
          </div>
        </div>

        {/* Revit reference */}
        {refRoomId && (
          <div style={{ marginBottom: 14, background: T.surfaceAlt, borderRadius: 6, padding: "8px 10px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <div>
              <div style={{ fontSize: 9, textTransform: "uppercase", color: T.textDim, marginBottom: 3, letterSpacing: "0.08em" }}>Revit Room</div>
              <div style={{ fontSize: 10, fontWeight: 600, color: T.textBright, fontFamily: "monospace" }}>#{refRoomId}</div>
            </div>
            {onHighlightRoom && (
              <button
                onClick={() => onHighlightRoom(solution)}
                title="Select this room in Revit (then click Locate Room in the Revit ribbon)"
                style={{
                  background: T.accent, color: "#fff", border: "none", borderRadius: 4,
                  padding: "5px 10px", fontSize: 10, fontWeight: 600, cursor: "pointer",
                  flexShrink: 0,
                }}
              >Locate in Revit ↗</button>
            )}
          </div>
        )}

        {/* Covers */}
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontSize: 9, textTransform: "uppercase", color: T.textDim, marginBottom: 6, letterSpacing: "0.08em" }}>
            Covers {coversKeys.length} issue{coversKeys.length !== 1 ? "s" : ""}
          </div>
          {coversKeys.map(k => {
            const px = getPrefix(k);
            const col = analytics.prefixColorMap[px] || T.textDim;
            return (
              <div key={k} style={{ display: "flex", alignItems: "center", gap: 5, marginBottom: 4, fontSize: 10 }}>
                <span style={{ width: 6, height: 6, borderRadius: 1, background: col, flexShrink: 0 }} />
                <span style={{ color: col, fontWeight: 600 }}>{px}</span>
                <span style={{ color: T.text }}>{k}</span>
              </div>
            );
          })}
        </div>

        {/* Conflicts with chosen */}
        {conflictsWithChosen.length > 0 && (
          <div style={{ marginBottom: 14, background: "rgba(220,38,38,0.06)", borderRadius: 6, padding: "8px 10px" }}>
            <div style={{ fontSize: 9, textTransform: "uppercase", color: T.rose, marginBottom: 6, letterSpacing: "0.08em" }}>
              Conflicts with current selection ({conflictsWithChosen.length})
            </div>
            {conflictsWithChosen.map(id => {
              const { action, component } = getSolutionMeta(id, opsData);
              const ac = ACTION_COLORS[action] || T.rose;
              const relatedIssues = analytics.valToKeys[id] || [];
              return (
                <div key={id} style={{ marginBottom: 6 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10 }}>
                    <span style={{ width: 4, height: 4, borderRadius: "50%", background: T.rose, flexShrink: 0 }} />
                    <Icon type={action} size={11} color={ac} />
                    <span style={{ color: ac, fontWeight: 600 }}>{action}</span>
                    <Icon type={component} size={11} color={T.rose} />
                    <span style={{ color: T.rose }}>{component}</span>
                    <span style={{ color: T.textDim, fontSize: 9, marginLeft: "auto" }}>{id.slice(0, 8)}</span>
                  </div>
                  {relatedIssues.length > 0 && (
                    <div style={{ paddingLeft: 14, marginTop: 3, display: "flex", flexWrap: "wrap", gap: "2px 6px" }}>
                      {relatedIssues.map(k => {
                        const px = getPrefix(k);
                        const col = analytics.prefixColorMap[px] || T.textDim;
                        return (
                          <span key={k} style={{ fontSize: 8, color: col, background: T.surfaceAlt, borderRadius: 3, padding: "1px 4px" }}>
                            {k}
                          </span>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* All in-config conflicts */}
        {inConfigConflicts.length > 0 && (
          <div>
            <div style={{ fontSize: 9, textTransform: "uppercase", color: T.textDim, marginBottom: 6, letterSpacing: "0.08em" }}>
              All conflicts in config ({inConfigConflicts.length})
            </div>
            {inConfigConflicts.map(id => {
              const { action, component } = getSolutionMeta(id, opsData);
              const ac = ACTION_COLORS[action] || T.textDim;
              const relatedIssues = analytics.valToKeys[id] || [];
              return (
                <div key={id} style={{ marginBottom: 6 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10 }}>
                    <span style={{ width: 4, height: 4, borderRadius: "50%", background: T.textDim, flexShrink: 0 }} />
                    <Icon type={action} size={11} color={ac} />
                    <span style={{ color: ac, fontWeight: 600 }}>{action}</span>
                    <Icon type={component} size={11} color={T.text} />
                    <span style={{ color: T.text }}>{component}</span>
                    <span style={{ color: T.textDim, fontSize: 9, marginLeft: "auto" }}>{id.slice(0, 8)}</span>
                  </div>
                  {relatedIssues.length > 0 && (
                    <div style={{ paddingLeft: 14, marginTop: 3, display: "flex", flexWrap: "wrap", gap: "2px 6px" }}>
                      {relatedIssues.map(k => {
                        const px = getPrefix(k);
                        const col = analytics.prefixColorMap[px] || T.textDim;
                        return (
                          <span key={k} style={{ fontSize: 8, color: col, background: T.surfaceAlt, borderRadius: 3, padding: "1px 4px" }}>
                            {k}
                          </span>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

      </div>
    </div>
  );
}

// ── Compact solution icon pair ──
function SolutionBadgeCompact({ value, opsData }) {
  const { action, component } = getSolutionMeta(value, opsData);
  const ac = ACTION_COLORS[action] || T.textDim;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
      <Icon type={action} size={12} color={ac} />
      <Icon type={component} size={12} color={T.textDim} />
    </span>
  );
}

// ── Issue card ──
function IssueCard({
  k, idx, isCh, isCov, isDone, pcol, sols, sorted, isExp,
  chosenValues, vtk, onChoose, onDeselect, onToggleExpand,
  opsData, compact, fill, solConflictCounts, activeConflictSet,
  isHighlighted, suggestedSol, onShowDetail, onNavigateToCorrelation,
  onHighlightRoom,
}) {
  const visible = isExp ? sorted : sorted.slice(0, MAX_VISIBLE);
  const hiddenCount = sorted.length - MAX_VISIBLE;

  const borderStr = isCh
    ? "1px solid #c7d7fb"
    : isHighlighted
    ? `2px solid ${T.accent}`
    : suggestedSol && !isCov
    ? `1px dashed ${T.accent}`
    : `1px solid ${T.border}`;

  return (
    <div
      data-issue-key={k}
      style={{
        width: fill ? "100%" : CARD_WIDTH,
        flexShrink: 0,
        background: T.surface,
        border: borderStr,
        borderRadius: 8,
        padding: compact ? "4px 6px 3px" : "10px 10px 8px",
        opacity: isCov && !isCh ? 0.7 : 1,
        transition: "border-color 0.2s, opacity 0.2s",
      }}
    >
      {/* Card header */}
      <div style={{ display: "flex", alignItems: "flex-start", gap: 5, marginBottom: compact ? 2 : 8 }}>
        <span style={{ fontSize: 9, color: T.textDim, minWidth: 16, textAlign: "right", paddingTop: 1 }}>#{idx + 1}</span>
        <span style={{ width: compact ? 6 : 8, height: compact ? 6 : 8, borderRadius: 2, background: pcol, flexShrink: 0, marginTop: 2 }} />
        <span style={{ fontSize: compact ? 9 : 10, fontWeight: 700, color: T.textBright, flex: 1, wordBreak: "break-all", lineHeight: 1.35 }}>
          {k}
        </span>
        {onNavigateToCorrelation && !compact && (
          <button
            onClick={e => { e.stopPropagation(); onNavigateToCorrelation(k); }}
            title="View in Correlation tab"
            style={{ background: "transparent", border: "none", color: T.accent, cursor: "pointer", fontSize: 11, padding: "0 1px", lineHeight: 1, flexShrink: 0 }}
          >⇗</button>
        )}
      </div>

      {/* Chosen badge */}
      {isCh && (
        <div style={{ display: "flex", alignItems: "center", gap: 4, marginBottom: compact ? 0 : 4 }}>
          <span style={{
            fontSize: 9, color: T.emerald, fontWeight: 600,
            background: "#ecfdf5", padding: "2px 6px", borderRadius: 4,
            flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
          }}>
            ✓ {isCh.slice(0, 12)}{isCh.length > 12 ? ".." : ""}
          </span>
          <button
            onClick={onDeselect}
            style={{ background: "transparent", border: "none", color: T.textDim, cursor: "pointer", fontSize: 11, padding: 0, lineHeight: 1 }}
          >✕</button>
        </div>
      )}

      {/* Covered badge */}
      {isCov && !isCh && (() => {
        const coveringAll = (vtk[isCov.value] || []).map(shortKey).join(", ");
        return (
          <div
            title={`"${isCov.value.slice(0, 14)}" chosen for ${shortKey(isCov.by)} → covers: ${coveringAll}`}
            style={{
              fontSize: 9, color: T.accent, background: T.accentLight,
              padding: "3px 6px", borderRadius: 4, marginBottom: compact ? 0 : 4,
              lineHeight: 1.4, cursor: "help",
            }}
          >
            covered via {shortKey(isCov.by)}
          </div>
        );
      })()}

      {/* Suggested solution ghost badge */}
      {suggestedSol && !isCh && !isCov && !compact && (
        <div style={{
          fontSize: 9, color: T.accent, background: "rgba(37,99,235,0.06)",
          padding: "3px 6px", borderRadius: 4, marginBottom: 4,
          border: `1px dashed ${T.accent}`, lineHeight: 1.4,
        }}>
          ~ {suggestedSol.slice(0, 12)}{suggestedSol.length > 12 ? ".." : ""} (suggested)
        </div>
      )}

      {/* Solutions list — only when pending */}
      {!compact && !isCh && !isCov && (
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          {visible.map(sol => {
            const cov = (vtk[sol] || []).length;
            const multi = cov > 1;
            const used = chosenValues.has(sol);
            const conflicted = activeConflictSet?.has(sol);
            const nConflicts = solConflictCounts?.[sol] || 0;
            return (
              <div key={sol} style={{ display: "flex", alignItems: "center", gap: 2 }}>
                <button
                  onClick={() => { onChoose(sol); onHighlightRoom?.(sol); }}
                  disabled={used}
                  title={`Covers ${cov} issue${cov > 1 ? "s" : ""}${nConflicts > 0 ? ` · ${nConflicts} conflict${nConflicts > 1 ? "s" : ""}` : ""}`}
                  style={{
                    background: conflicted ? "rgba(220,38,38,0.15)" : T.surfaceAlt,
                    border: `${multi && !conflicted ? "1.5px solid #16a34a" : `1px solid ${conflicted ? "rgba(220,38,38,0.35)" : T.border}`}`,
                    borderRadius: 4, padding: "5px 7px", fontSize: 10,
                    cursor: used ? "default" : "pointer",
                    color: used ? T.textDim : T.text,
                    fontWeight: 400,
                    opacity: used ? 0.35 : 1,
                    display: "flex", alignItems: "center", gap: 5,
                    flex: 1, textAlign: "left",
                  }}
                >
                  <SolutionBadgeCompact value={sol} opsData={opsData} />
                  <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {sol.slice(0, 12)}{sol.length > 12 ? ".." : ""}
                  </span>
                  {multi && <span style={{ fontSize: 8, color: "#16a34a", flexShrink: 0 }}>×{cov}</span>}
                  {nConflicts > 0 && (
                    <span style={{ fontSize: 8, color: T.rose, fontWeight: 700, flexShrink: 0 }}>!{nConflicts}</span>
                  )}
                </button>
                {onShowDetail && (
                  <button
                    onClick={() => { onShowDetail(sol); onHighlightRoom?.(sol); }}
                    title="View solution details / locate in Revit"
                    style={{ background: "transparent", border: "none", color: T.textDim, cursor: "pointer", fontSize: 11, padding: "0 3px", lineHeight: 1, flexShrink: 0 }}
                  >ℹ</button>
                )}
              </div>
            );
          })}

          {hiddenCount > 0 && (
            <button
              onClick={onToggleExpand}
              style={{
                background: "transparent", border: `1px dashed ${T.border}`,
                borderRadius: 4, padding: "4px 7px", fontSize: 9,
                color: T.textDim, cursor: "pointer", width: "100%",
              }}
            >
              {isExp ? "▲ show less" : `▼ +${hiddenCount} more`}
            </button>
          )}
        </div>
      )}

      {/* Option count footer */}
      {(compact || isDone) && (
        <div style={{ fontSize: 9, color: T.textDim, marginTop: 2 }}>
          {sols.length} option{sols.length !== 1 ? "s" : ""}
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════
// DECISION TAB
// ══════════════════════════════════════════════════════════════
export default function DecisionTabNew({
  analytics, opsData, conflictsData,
  highlightedIssues, onClearHighlight, onNavigateToCorrelation,
}) {
  const [chosen, setChosen] = useState({});
  const [chosenHistory, setChosenHistory] = useState([]);   // undo stack (max 20)
  const [expandedCards, setExpandedCards] = useState(new Set());
  const [exportStatus, setExportStatus] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [collapsedGroups, setCollapsedGroups] = useState(new Set());
  const [suggestedChoices, setSuggestedChoices] = useState(null);  // { key: sol } | null
  const [showConflictGraph, setShowConflictGraph] = useState(false);
  const [modalSolution, setModalSolution] = useState(null);
  const [resolvedPanelHeight, setResolvedPanelHeight] = useState(180);

  const onDividerMouseDown = useCallback((e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startH = resolvedPanelHeight;
    const onMove = (me) => setResolvedPanelHeight(Math.max(60, Math.min(600, startH + startY - me.clientY)));
    const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }, [resolvedPanelHeight]);

  const highlightRoom = useCallback(async (solutionId) => {
    const op = opsData?.[solutionId];
    const refRoomId = op?.params?.ref_room_id;
    if (!refRoomId) return;
    try {
      await fetch('/api/revit-highlight', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          operation_id: solutionId,
          ref_room_id: refRoomId,
          ref_wall_id: op.params.ref_wall_id || null,
          change_operation: op.change_operation || null,
          component_category: op.component_category || null,
          timestamp: Date.now(),
        }),
      });
    } catch {}
  }, [opsData]);

  const allSol = analytics.allSolutions;
  const vtk = analytics.valToKeys;
  const keys = analytics.orderedKeys;

  // ── Undo-aware chosen setter ──
  const setChosenWithHistory = useCallback((nextOrFn) => {
    setChosenHistory(h => {
      const updated = [...h, chosen];
      return updated.length > 20 ? updated.slice(-20) : updated;
    });
    setChosen(nextOrFn);
  }, [chosen]);

  const undo = useCallback(() => {
    if (chosenHistory.length === 0) return;
    const prev = chosenHistory[chosenHistory.length - 1];
    setChosen(prev);
    setChosenHistory(h => h.slice(0, h.length - 1));
  }, [chosenHistory]);

  // ── Auto-suggest ──
  const runAutoSuggest = useCallback(() => {
    const suggestions = greedySuggest(keys, allSol, vtk, conflictsData, chosen);
    if (suggestions.length === 0) return;
    const sMap = {};
    for (const { key, sol } of suggestions) sMap[key] = sol;
    setSuggestedChoices(sMap);
  }, [keys, allSol, vtk, conflictsData, chosen]);

  const acceptSuggestion = useCallback(() => {
    if (!suggestedChoices) return;
    setChosenWithHistory(prev => ({ ...prev, ...suggestedChoices }));
    setSuggestedChoices(null);
  }, [suggestedChoices, setChosenWithHistory]);

  // ── Export ──
  const handleExport = async () => {
    const solutions = [...new Set(Object.values(chosen))].sort((a, b) => a.localeCompare(b));
    const enriched = solutions.map(sol => ({ operation_id: sol, ...(opsData?.[sol] || {}) }));
    const now = new Date();
    const pad = n => String(n).padStart(2, "0");
    const filename = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}.json`;
    try {
      const res = await fetch("/api/save-output", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename, data: { [filename.replace(".json", "")]: enriched } }),
      });
      if (!res.ok) throw new Error();
      setExportStatus("ok");
    } catch {
      setExportStatus("err");
    }
    setTimeout(() => setExportStatus(null), 2500);
  };

  // ── Derived values ──
  const chosenValues = useMemo(() => new Set(Object.values(chosen)), [chosen]);

  const solConflictCounts = useMemo(() => {
    if (!conflictsData) return {};
    const inConfig = analytics.allValsSet;
    const result = {};
    for (const [sol, conflicts] of Object.entries(conflictsData)) {
      const n = conflicts.filter(id => inConfig.has(id)).length;
      if (n > 0) result[sol] = n;
    }
    return result;
  }, [conflictsData, analytics.allValsSet]);

  const activeConflictSet = useMemo(() => {
    if (!conflictsData) return new Set();
    const inConfig = analytics.allValsSet;
    const s = new Set();
    for (const sol of chosenValues)
      for (const id of (conflictsData[sol] || []))
        if (inConfig.has(id)) s.add(id);
    return s;
  }, [conflictsData, chosenValues, analytics.allValsSet]);

  const coveredKeys = useMemo(() => {
    const c = {};
    for (const [ck, cv] of Object.entries(chosen))
      for (const k of (vtk[cv] || []))
        if (k !== ck && !chosen[k] && !c[k]) c[k] = { by: ck, value: cv };
    return c;
  }, [chosen, vtk]);

  const resolved = useCallback((k) => !!chosen[k] || !!coveredKeys[k], [chosen, coveredKeys]);
  const rc = useMemo(() => keys.filter(resolved).length, [keys, resolved]);

  const pendingKeys = useMemo(() => keys.filter(k => !resolved(k)), [keys, resolved]);
  const resolvedKeys = useMemo(() => keys.filter(k => resolved(k)), [keys, resolved]);

  // Prefix stats across ALL keys
  const prefixStats = useMemo(() => {
    const stats = {};
    for (const k of keys) {
      const px = getPrefix(k);
      if (!stats[px]) stats[px] = { total: 0, resolved: 0 };
      stats[px].total++;
      if (chosen[k] || coveredKeys[k]) stats[px].resolved++;
    }
    return stats;
  }, [keys, chosen, coveredKeys]);

  // Grouped pending keys (filtered by search)
  const pendingGroups = useMemo(() => {
    const q = searchQuery.toLowerCase();
    const filtered = q ? pendingKeys.filter(k => k.toLowerCase().includes(q)) : pendingKeys;
    const groups = {};
    for (const k of filtered) {
      const px = getPrefix(k);
      if (!groups[px]) groups[px] = [];
      groups[px].push(k);
    }
    return Object.entries(groups).sort(([a], [b]) => a.localeCompare(b));
  }, [pendingKeys, searchQuery]);

  // Highlighted issues from cross-tab navigation
  const highlightSet = useMemo(() => {
    if (!highlightedIssues) return new Set();
    return new Set(Array.isArray(highlightedIssues) ? highlightedIssues : [highlightedIssues]);
  }, [highlightedIssues]);

  // Auto-clear highlight after 3s
  useEffect(() => {
    if (!highlightedIssues) return;
    const t = setTimeout(() => onClearHighlight?.(), 3000);
    return () => clearTimeout(t);
  }, [highlightedIssues]);

  // Auto-scroll to first highlighted pending card
  useEffect(() => {
    if (!highlightedIssues) return;
    const hl = Array.isArray(highlightedIssues) ? highlightedIssues : [highlightedIssues];
    const firstPending = hl.find(k => pendingKeys.includes(k));
    if (firstPending) {
      const el = document.querySelector(`[data-issue-key="${firstPending}"]`);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    }
  }, [highlightedIssues]);

  const toggleCard = k => setExpandedCards(p => { const n = new Set(p); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const toggleGroup = px => setCollapsedGroups(p => { const n = new Set(p); if (n.has(px)) n.delete(px); else n.add(px); return n; });

  const makeCard = (k, compact = false, fill = false) => {
    const isCov = coveredKeys[k];
    const isCh = chosen[k] || null;
    const isDone = !!isCh || !!isCov;
    const px = getPrefix(k);
    const pcol = analytics.prefixColorMap[px] || T.accent;
    const sols = allSol[k] || [];
    const sorted = [...sols].sort((a, b) => (vtk[b] || []).length - (vtk[a] || []).length);
    const idx = keys.indexOf(k);
    return (
      <IssueCard
        key={k}
        k={k} idx={idx}
        isCh={isCh} isCov={isCov} isDone={isDone}
        pcol={pcol} sols={sols} sorted={sorted}
        isExp={expandedCards.has(k)}
        chosenValues={chosenValues} vtk={vtk}
        onChoose={sol => setChosenWithHistory(p => ({ ...p, [k]: sol }))}
        onDeselect={() => setChosenWithHistory(p => { const n = { ...p }; delete n[k]; return n; })}
        onToggleExpand={() => toggleCard(k)}
        opsData={opsData}
        compact={compact}
        fill={fill}
        solConflictCounts={solConflictCounts}
        activeConflictSet={activeConflictSet}
        isHighlighted={highlightSet.has(k)}
        suggestedSol={suggestedChoices?.[k] || null}
        onShowDetail={sol => setModalSolution(sol)}
        onNavigateToCorrelation={onNavigateToCorrelation}
        onHighlightRoom={highlightRoom}
      />
    );
  };

  // Resolved grid
  const COLS = 6, MAX_ROWS = 4;
  const resolvedVisible = resolvedKeys.slice(0, COLS * MAX_ROWS);

  // Button style helpers
  const bBase = { background: "transparent", border: `1px solid ${T.border}`, borderRadius: 4, padding: "4px 10px", fontSize: 10, cursor: "pointer", color: T.text, fontWeight: 500 };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0, height: "calc(100vh - 140px)", minHeight: 400 }}>

      {/* ── Modals / overlays ── */}
      {modalSolution && (
        <SolutionDetailModal
          solution={modalSolution}
          opsData={opsData}
          analytics={analytics}
          conflictsData={conflictsData}
          chosenValues={chosenValues}
          onClose={() => setModalSolution(null)}
          onHighlightRoom={highlightRoom}
        />
      )}

      {showConflictGraph && (
        <div style={{ position: "fixed", right: 24, top: 110, zIndex: 100, width: 280, boxShadow: "0 4px 20px rgba(0,0,0,0.14)" }}>
          <ConflictGraphPanel
            chosenValues={chosenValues}
            conflictsData={conflictsData}
            opsData={opsData}
            onClose={() => setShowConflictGraph(false)}
          />
        </div>
      )}

      {/* ── Header ── */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8, flexShrink: 0 }}>
        <div>
          <div style={{ fontSize: 12, fontWeight: 700, color: T.textBright }}>Issue Resolution</div>
          <div style={{ fontSize: 10, color: T.textDim }}>
            Select solutions to resolve all compliance issues.
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: T.accent }}>
            {rc}<span style={{ color: T.textDim, fontWeight: 400 }}>/{keys.length}</span>
          </span>
          {Object.keys(chosen).length > 0 && (
            <button onClick={() => setChosenWithHistory({})} style={{ ...bBase, color: T.rose }}>Reset</button>
          )}
          <button
            onClick={handleExport}
            disabled={Object.keys(chosen).length === 0}
            style={{
              background: Object.keys(chosen).length === 0 ? T.surfaceAlt : T.accentLight,
              border: `1px solid ${Object.keys(chosen).length === 0 ? T.border : "#c7d7fb"}`,
              borderRadius: 4, padding: "4px 12px",
              color: Object.keys(chosen).length === 0 ? T.textDim : T.accent,
              fontSize: 10, cursor: Object.keys(chosen).length === 0 ? "default" : "pointer",
              fontWeight: 600, whiteSpace: "nowrap",
            }}
          >
            {exportStatus === "ok" ? "✓ Saved" : exportStatus === "err" ? "✗ Error" : "Export JSON"}
          </button>
        </div>
      </div>

      {/* ── Toolbar ── */}
      <div style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 8, flexShrink: 0, flexWrap: "wrap" }}>
        <input
          placeholder="Filter issues..."
          value={searchQuery}
          onChange={e => setSearchQuery(e.target.value)}
          style={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 6, padding: "4px 10px", color: T.text, fontSize: 11, width: 180, outline: "none" }}
        />
        <button onClick={undo} disabled={chosenHistory.length === 0}
          style={{ ...bBase, opacity: chosenHistory.length === 0 ? 0.4 : 1 }}
          title="Undo last selection">↩ Undo</button>
        {!suggestedChoices ? (
          <button onClick={runAutoSuggest} style={{ ...bBase, color: T.accent, borderColor: "#c7d7fb", background: T.accentLight }}>
            Auto-Suggest
          </button>
        ) : (
          <>
            <button onClick={acceptSuggestion} style={{ ...bBase, color: T.emerald, borderColor: T.emerald }}>Accept All</button>
            <button onClick={() => setSuggestedChoices(null)} style={{ ...bBase, color: T.rose }}>Discard</button>
          </>
        )}
        <button
          onClick={() => setShowConflictGraph(v => !v)}
          style={{ ...bBase, color: showConflictGraph ? T.accent : T.textDim, borderColor: showConflictGraph ? T.accent : T.border }}
        >
          {showConflictGraph ? "▸ Conflict Graph" : "Conflict Graph"}
        </button>
      </div>

      {/* ── Progress bar ── */}
      <div style={{ height: 4, background: T.surfaceAlt, borderRadius: 2, marginBottom: 12, overflow: "hidden", flexShrink: 0 }}>
        <div style={{
          height: "100%",
          width: `${keys.length > 0 ? (rc / keys.length) * 100 : 0}%`,
          background: `linear-gradient(90deg, ${T.accent}, ${T.teal})`,
          borderRadius: 2,
          transition: "width 0.3s",
        }} />
      </div>

      {/* ── Top half: pending issues (grouped) ── */}
      <div style={{ flex: 1, overflowY: "auto", overflowX: "hidden", minHeight: 0 }}>
        <div style={{ fontSize: 10, fontWeight: 600, color: T.textDim, marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Pending · {pendingKeys.length}
          {searchQuery ? ` (${pendingGroups.reduce((a, [, g]) => a + g.length, 0)} shown)` : ""}
        </div>
        {pendingKeys.length === 0 ? (
          <div style={{ fontSize: 11, color: T.emerald, padding: "12px 0" }}>All issues resolved ✓</div>
        ) : searchQuery && pendingGroups.length === 0 ? (
          <div style={{ fontSize: 11, color: T.textDim, padding: "12px 0" }}>No issues match filter.</div>
        ) : (
          pendingGroups.map(([prefix, gkeys]) => (
            <div key={prefix} style={{ marginBottom: 10 }}>
              <PrefixGroupHeader
                prefix={prefix}
                totalKeys={prefixStats[prefix]?.total || 0}
                resolvedCount={prefixStats[prefix]?.resolved || 0}
                isCollapsed={collapsedGroups.has(prefix)}
                onToggle={() => toggleGroup(prefix)}
                prefixColor={analytics.prefixColorMap[prefix] || T.accent}
              />
              {!collapsedGroups.has(prefix) && (
                <div style={{ overflowX: "auto", transform: "scaleY(-1)" }}>
                  <div style={{ display: "flex", gap: 8, alignItems: "flex-start", width: "max-content", transform: "scaleY(-1)", paddingTop: 4 }}>
                    {gkeys.map(k => makeCard(k, false, false))}
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* ── Divider (draggable) ── */}
      {resolvedKeys.length > 0 && (
        <div
          onMouseDown={onDividerMouseDown}
          style={{
            flexShrink: 0,
            borderTop: `2px solid ${T.border}`,
            margin: "10px 0 0",
            position: "relative",
            cursor: "ns-resize",
            padding: "4px 0 4px",
            userSelect: "none",
          }}
        >
          <span style={{
            position: "absolute", top: -9, left: 0,
            fontSize: 10, fontWeight: 600, color: T.emerald,
            background: T.bg, paddingRight: 8,
            textTransform: "uppercase", letterSpacing: "0.08em",
          }}>
            Resolved · {resolvedKeys.length}
          </span>
          <span style={{
            position: "absolute", top: -7, right: 0,
            fontSize: 8, color: T.textDim,
            background: T.bg, paddingLeft: 8,
          }}>⇕ drag</span>
        </div>
      )}

      {/* ── Bottom half: resolved issues (compact grid) ── */}
      {resolvedKeys.length > 0 && (
        <div style={{ flexShrink: 0, height: resolvedPanelHeight, overflowY: "auto", paddingBottom: 8 }}>
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${COLS}, 1fr)`, gap: 8 }}>
            {resolvedVisible.map(k => makeCard(k, true, true))}
          </div>
          {resolvedKeys.length > COLS * MAX_ROWS && (
            <div style={{ fontSize: 9, color: T.textDim, textAlign: "center", marginTop: 6 }}>
              +{resolvedKeys.length - COLS * MAX_ROWS} more resolved (not shown)
            </div>
          )}
        </div>
      )}
    </div>
  );
}
