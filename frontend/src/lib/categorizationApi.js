/**
 * Category suggestions for the ledger (Workstream B).
 * Suggestions are optional extras: any failure simply means "no suggestions".
 */

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '');

const BUCKETS = ['Needs', 'Wants', 'Savings'];
const UNCATEGORIZED = 'Uncategorized';

/** A spending row that has no real category yet: Uncategorized, or the catch-all "Other <bucket>". */
export function needsCategory(row) {
  if (!row || row.type === 'credit' || row.isInvestment) return false;
  if (BUCKETS.includes(row.bucket)) {
    return row.category === UNCATEGORIZED || row.category === `Other ${row.bucket}`;
  }
  return row.bucket === UNCATEGORIZED || row.category === UNCATEGORIZED;
}

/** Changes whenever the set of rows that could get a suggestion changes; used to decide when to re-fetch. */
export function suggestionRequestKey(rows = []) {
  return rows
    .filter((row) => row.ledgerId && needsCategory(row))
    .map((row) => `${row.ledgerId}:${row.rowVersion}`)
    .sort()
    .join(',');
}

/** Fetch suggestions for the signed-in user. Returns {} when signed out, offline or on any error. */
export async function fetchCategorySuggestions(token) {
  if (!token) return {};
  try {
    const res = await fetch(`${API_BASE}/api/categorization/suggestions`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return {};
    const data = await res.json();
    const byLedgerId = {};
    (data.suggestions || []).forEach((s) => {
      if (s && s.ledgerId) byLedgerId[s.ledgerId] = s;
    });
    return byLedgerId;
  } catch {
    return {};
  }
}

/**
 * The suggestion to show for a row, or null.
 * Re-checks the row as it is now, so a suggestion fetched before an edit is never shown on a row
 * that has since been categorized, and a bucket the user chose is never overridden.
 */
export function suggestionForRow(row, byLedgerId = {}) {
  if (!row?.ledgerId || !needsCategory(row)) return null;
  const suggestion = byLedgerId[row.ledgerId];
  if (!suggestion || !suggestion.bucket || !suggestion.category) return null;
  if (BUCKETS.includes(row.bucket) && suggestion.bucket !== row.bucket) return null;
  return suggestion;
}
