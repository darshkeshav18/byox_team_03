/**
 * JWT-authenticated API client using relative /api/... routes by default.
 * VITE_API_BASE_URL defaults to empty and acts only as an optional override.
 */

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '');

export const STORAGE_KEYS = {
  TOKEN: 'mw_token',
  USER: 'mw_user',
  PROFILE: 'mw_profile',
  EXPENSES: 'mw_expenses',
  ACCOUNTS: 'mw_accounts',
  SUBSCRIPTIONS: 'mw_subscriptions',
  GOALS: 'mw_goals',
  PREFERENCES: 'mw_preferences',
};

export function getStoredToken() {
  return localStorage.getItem(STORAGE_KEYS.TOKEN) || '';
}

export function setStoredToken(token) {
  if (token) localStorage.setItem(STORAGE_KEYS.TOKEN, token);
  else localStorage.removeItem(STORAGE_KEYS.TOKEN);
}

export function clearSessionStorage() {
  Object.values(STORAGE_KEYS).forEach((k) => localStorage.removeItem(k));
}

async function parseError(res, fallback) {
  const text = await res.text();
  try {
    const json = JSON.parse(text);
    return json.error || json.detail || fallback;
  } catch {
    return text.slice(0, 120) || fallback;
  }
}

async function requestJson(path, options = {}, token = '') {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const message = await parseError(res, `Request failed (${res.status})`);
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export function loginUser(username, password) {
  return requestJson('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export function registerUser(username, email, password) {
  return requestJson('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, email, password }),
  });
}

export function fetchUserData(token) {
  return requestJson('/api/user/data', { method: 'GET' }, token);
}

export function requestChat(token, message, conversation, consentReceipt, context = {}) {
  return requestJson('/api/chat', {
    method: 'POST',
    body: JSON.stringify({ message, conversation, consentReceipt, ...context }),
    signal: AbortSignal.timeout(10_000),
  }, token);
}

export function requestChatCategoryAction(token, consentReceipt, item, operation) {
  return requestJson(`/api/transactions/${encodeURIComponent(item.ledgerId)}/category`, {
    method: 'PATCH',
    body: JSON.stringify({ consentReceipt, actionId: item.actionId, operation }),
    signal: AbortSignal.timeout(10_000),
  }, token);
}

export function updateChatConsent(token, accepted, textMode = '') {
  return requestJson('/api/chat/consent', accepted ? {
    method: 'PUT',
    body: JSON.stringify({ adult: true, accepted: true, textMode }),
  } : { method: 'DELETE' }, token);
}

export function requestChatIndexBatch(token, consentReceipt, signal) {
  return requestJson('/api/chat/search/index', {
    method: 'POST',
    body: JSON.stringify({ consentReceipt }),
    signal,
  }, token);
}
export function syncUserData(token, payload) {
  return requestJson(
    '/api/user/data',
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    token,
  );
}

export function fetchMetaConstants() {
  return requestJson('/api/meta/constants', { method: 'GET' });
}

export function issueReportDownloadToken(token) {
  return requestJson('/api/report/token', { method: 'POST' }, token);
}

export function buildAbsoluteReportUrl(kind, dlToken) {
  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  return `${origin}${API_BASE}/api/report/${kind}?dl_token=${encodeURIComponent(dlToken)}`;
}

export function fetchAdminAnalytics(token) {
  return requestJson('/api/admin/analytics', { method: 'GET' }, token);
}

export function fetchAccounts(token) {
  return requestJson('/api/accounts', { method: 'GET' }, token);
}

export function createAccount(token, payload) {
  return requestJson(
    '/api/accounts',
    { method: 'POST', body: JSON.stringify(payload) },
    token,
  );
}

export function updateAccount(token, accountId, payload) {
  return requestJson(
    `/api/accounts/${encodeURIComponent(accountId)}`,
    { method: 'PATCH', body: JSON.stringify(payload) },
    token,
  );
}

export function mergeAccountsApi(token, targetId, sourceAccountId) {
  return requestJson(
    `/api/accounts/${encodeURIComponent(targetId)}/merge`,
    { method: 'POST', body: JSON.stringify({ sourceAccountId }) },
    token,
  );
}

export function deactivateAccountApi(token, accountId) {
  return requestJson(
    `/api/accounts/${encodeURIComponent(accountId)}/deactivate`,
    { method: 'POST' },
    token,
  );
}

export function deleteAccountApi(token, accountId) {
  return requestJson(
    `/api/accounts/${encodeURIComponent(accountId)}`,
    { method: 'DELETE' },
    token,
  );
}

export function flipTransactionKindApi(token, ledgerId, payload) {
  return requestJson(
    `/api/transactions/${encodeURIComponent(ledgerId)}/kind`,
    { method: 'PATCH', body: JSON.stringify(payload) },
    token,
  );
}

export function confirmSuggestedTransferApi(token, suggestedPairId) {
  return requestJson(
    '/api/transactions/transfers/confirm',
    { method: 'POST', body: JSON.stringify({ suggestedPairId }) },
    token,
  );
}

export function dismissSuggestedTransferApi(token, suggestedPairId) {
  return requestJson(
    '/api/transactions/transfers/dismiss',
    { method: 'POST', body: JSON.stringify({ suggestedPairId }) },
    token,
  );
}

export function fetchHealthScore(token) {
  return requestJson('/api/analytics/health-score', { method: 'GET' }, token);
}

export function submitBugReport(token, payload) {
  return requestJson(
    '/api/feedback/bugs',
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    token,
  );
}

export function fetchBugReports(token) {
  return requestJson('/api/feedback/bugs', { method: 'GET' }, token);
}
