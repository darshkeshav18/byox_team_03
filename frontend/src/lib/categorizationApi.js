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

/** Changes whenever any saved row changes; used to decide when to re-fetch suggestions and "Auto" tags. */
export function categoryInfoRequestKey(rows = []) {
  return rows
    .filter((row) => row?.ledgerId)
    .map((row) => `${row.ledgerId}:${row.rowVersion}`)
    .sort()
    .join(',');
}

function indexByLedgerId(list) {
  const byLedgerId = {};
  (list || []).forEach((item) => {
    if (item && item.ledgerId) byLedgerId[item.ledgerId] = item;
  });
  return byLedgerId;
}

/**
 * Fetch suggestions, the rows the app categorized automatically, and the rows whose merchant can be
 * remembered, for the signed-in user.
 * Returns empty results when signed out, offline or on any error.
 */
export async function fetchCategoryInfo(token) {
  const empty = { suggestions: {}, autoCategorized: {}, rememberable: {} };
  if (!token) return empty;
  try {
    const res = await fetch(`${API_BASE}/api/categorization/suggestions`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return empty;
    const data = await res.json();
    return {
      suggestions: indexByLedgerId(data.suggestions),
      autoCategorized: indexByLedgerId(data.autoCategorized),
      rememberable: indexByLedgerId(data.rememberable),
    };
  } catch {
    return empty;
  }
}

/** Fetch suggestions for the signed-in user. Returns {} when signed out, offline or on any error. */
export async function fetchCategorySuggestions(token) {
  return (await fetchCategoryInfo(token)).suggestions;
}

/**
 * True while a row still has the bucket and category the app chose for it automatically.
 * Compares with the row as it is now, so the tag goes away as soon as the user changes the category.
 */
export function isAutoCategorized(row, autoByLedgerId = {}) {
  if (!row?.ledgerId || row.type === 'credit') return false;
  const auto = autoByLedgerId[row.ledgerId];
  return Boolean(auto) && auto.bucket === row.bucket && auto.category === row.category;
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

/** Window event sent after a merchant category was remembered, so open views can re-fetch. */
export const CATEGORY_REMEMBERED_EVENT = 'moneywise:category-remembered';

/**
 * The merchant name MoneyWise can remember a category for on this row, or null.
 * Null for guests, typed-in rows, credits, investments and payees that cannot be identified.
 */
export function rememberableMerchant(row, rememberableByLedgerId = {}) {
  if (!row?.ledgerId || row.type === 'credit' || row.isInvestment) return null;
  return rememberableByLedgerId[row.ledgerId]?.merchant || null;
}

/**
 * Ask the server to remember this category for the row's merchant, for future payments.
 * Call it only after the category was saved on the row: the server checks that and refuses otherwise.
 * Returns true when remembered. Never throws; the row's own category is not affected either way.
 */
export async function rememberCategory(token, { ledgerId, bucket, category } = {}) {
  if (!token || !ledgerId || !bucket || !category) return false;
  try {
    const res = await fetch(`${API_BASE}/api/categorization/remember`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ ledgerId, bucket, category }),
    });
    if (!res.ok) return false;
    if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
      window.dispatchEvent(new Event(CATEGORY_REMEMBERED_EVENT));
    }
    return true;
  } catch {
    return false;
  }
}
