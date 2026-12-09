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

export const MAX_STATEMENT_CSV_BYTES = 1_048_576;

/**
 * Compute an ingest timestamp in epoch ms safe for IST classroom demos without
 * mutating global server UTC capture-date rules: keeps monotonic +6s spacing so
 * sequential clicks never hit the 5s dedupe window accidentally, and shifts early-morning
 * 00:00-05:29 IST captures onto the same IST calendar day.
 */
export function buildDemoIngestTimestamp(lastSentMs = 0, nowMs = Date.now()) {
  const istOffsetMs = 330 * 60 * 1000;
  const istNow = new Date(nowMs + istOffsetMs);
  const utcDate = new Date(nowMs).toISOString().slice(0, 10);
  const istDate = istNow.toISOString().slice(0, 10);
  let baseMs = nowMs;
  if (utcDate !== istDate) {
    // Shift past 05:30 IST so UTC date matches the active IST calendar day
    baseMs = Date.UTC(istNow.getUTCFullYear(), istNow.getUTCMonth(), istNow.getUTCDate(), 6, 30, 0) - istOffsetMs;
  }
  return Math.max(baseMs, (Number(lastSentMs) || 0) + 6000);
}

/**
 * Fetch curated SMS/notification presets for the allowlisted demo account.
 * Returns null when unauthorized, forbidden (non-demo user), or offline.
 */
export async function fetchDemoPresets(token) {
  if (!token) return null;
  try {
    const res = await fetch(`${API_BASE}/api/demo/presets`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * Post a synthetic bank capture through the REAL /api/ingest endpoint under the demo JWT.
 */
export async function submitDemoIngest(token, payload) {
  const res = await fetch(`${API_BASE}/api/ingest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.detail || `Ingest failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

/** Fetch the synthetic demo bank statement CSV matching the seeded demo dataset. */
export async function fetchDemoStatementSample(token) {
  const res = await fetch(`${API_BASE}/api/demo/statement-sample`, {
    method: 'GET',
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Failed to load demo statement (${res.status})`);
  }
  return data;
}

/** Reset and re-seed the signed-in allowlisted demo account back to its clean starter state. */
export async function resetDemoAccount(token) {
  const res = await fetch(`${API_BASE}/api/demo/reset`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Failed to reset demo account (${res.status})`);
  }
  return data;
}

/** Parse and match a CSV statement against the signed-in user's ledger (read-only preview). */
export async function previewStatementCsv(token, { filename, csvText }) {
  const byteLength = new TextEncoder().encode(csvText || '').length;
  if (!byteLength) {
    throw new Error('The selected CSV file is empty.');
  }
  if (byteLength > MAX_STATEMENT_CSV_BYTES) {
    throw new Error('CSV file exceeds the 1 MB limit for serverless verification.');
  }
  const res = await fetch(`${API_BASE}/api/statements/preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ filename: filename || 'statement.csv', csvText }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || data.detail || `Preview failed (${res.status})`);
  }
  return data;
}

/** Apply approved statement verifications, corrections, and missing row additions. */
export async function applyStatementVerification(token, payload) {
  const res = await fetch(`${API_BASE}/api/statements/apply`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.detail || `Apply failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

/** Return 'Verified' or 'Corrected' for a row whose rowVersion still matches what was verified. */
export function verificationStatusForRow(row, verificationMap = {}) {
  if (!row?.ledgerId) return null;
  const entry = verificationMap[row.ledgerId];
  if (!entry || entry.rowVersion !== row.rowVersion) return null;
  return entry.status || null;
}

function escapeCsvCell(value) {
  let str = String(value ?? '');
  if (/^[=+\-@\t\r]/.test(str)) {
    str = `'${str}`;
  }
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

/** Build a CSV download string containing verified/corrected ledger rows (formula-injection safe). */
export function buildVerifiedCsv(expenses = [], verificationMap = {}) {
  const header = ['Date', 'Type', 'Merchant / Note', 'Amount (INR)', 'Bucket', 'Category', 'Verification Status'];
  const rows = expenses
    .map((exp) => ({ exp, status: verificationStatusForRow(exp, verificationMap) }))
    .filter(({ status }) => Boolean(status))
    .map(({ exp, status }) => [
      exp.date || '',
      exp.type === 'credit' ? 'Credit' : 'Debit',
      exp.note || '',
      Number(exp.amount || 0).toFixed(2),
      exp.bucket || '',
      exp.category || '',
      status,
    ]);
  return [header, ...rows].map((cells) => cells.map(escapeCsvCell).join(',')).join('\n');
}
