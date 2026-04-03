import React from "react";

/**
 * Inline SVG icons for actions (CREATE, MODIFY, SWAP, DELETE)
 * and components (WALL, DOOR, COLUMN, WINDOW, SLAB, STAIR, RAMP).
 *
 * Usage:  <Icon type="CREATE" size={16} color="#2563eb" />
 *
 * When you have real icon assets, replace the SVG paths here
 * or swap to an image-based approach.
 */
export function Icon({ type, size = 16, color = "#52525b" }) {
  const s = size;
  const icons = {
    CREATE: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round">
        <line x1="12" y1="5" x2="12" y2="19" />
        <line x1="5" y1="12" x2="19" y2="12" />
      </svg>
    ),
    MODIFY: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M17 3a2.85 2.85 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5Z" />
      </svg>
    ),
    SWAP: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M8 3L4 7l4 4" /><path d="M4 7h16" />
        <path d="M16 21l4-4-4-4" /><path d="M20 17H4" />
      </svg>
    ),
    DELETE: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round">
        <path d="M3 6h18" />
        <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
      </svg>
    ),
    WALL: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5">
        <rect x="2" y="4" width="20" height="16" rx="1" />
        <line x1="2" y1="10" x2="22" y2="10" />
        <line x1="2" y1="16" x2="22" y2="16" />
        <line x1="8" y1="4" x2="8" y2="10" />
        <line x1="16" y1="4" x2="16" y2="10" />
        <line x1="12" y1="10" x2="12" y2="16" />
      </svg>
    ),
    DOOR: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5">
        <rect x="5" y="2" width="14" height="20" rx="1" />
        <circle cx="16" cy="12" r="1" fill={color} />
      </svg>
    ),
    COLUMN: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5">
        <rect x="8" y="4" width="8" height="16" rx="1" />
        <line x1="6" y1="4" x2="18" y2="4" />
        <line x1="6" y1="20" x2="18" y2="20" />
      </svg>
    ),
    WINDOW: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5">
        <rect x="3" y="5" width="18" height="14" rx="1" />
        <line x1="12" y1="5" x2="12" y2="19" />
        <line x1="3" y1="12" x2="21" y2="12" />
      </svg>
    ),
    SLAB: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5">
        <path d="M4 8l4-4h8l4 4" />
        <rect x="2" y="8" width="20" height="6" rx="1" />
        <path d="M4 14v4" /><path d="M20 14v4" />
      </svg>
    ),
    STAIR: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 20h4v-4h4v-4h4v-4h4" />
      </svg>
    ),
    RAMP: (
      <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 20L20 6" /><path d="M4 20h16" /><path d="M20 6v14" />
      </svg>
    ),
  };

  return icons[type] || (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2">
      <circle cx="12" cy="12" r="6" />
    </svg>
  );
}

// Action type → color mapping
export const ACTION_COLORS = {
  CREATE:  "#059669",
  MODIFY:  "#2563eb",
  SWAP:    "#d97706",
  DELETE:  "#dc2626",
};

/**
 * Real lookup: derive action + component from operations_summary data.
 * Returns UNKNOWN action/component if the value is not found.
 */
export function getSolutionMeta(solValue, opsData) {
  if (opsData && opsData[solValue]) {
    const op = opsData[solValue];
    return {
      action:    op.change_operation   || "UNKNOWN",
      component: op.component_category || "UNKNOWN",
    };
  }
  return { action: "UNKNOWN", component: "UNKNOWN" };
}

/** @deprecated use getSolutionMeta */
export function getPlaceholderMeta(solValue) {
  return getSolutionMeta(solValue, null);
}
