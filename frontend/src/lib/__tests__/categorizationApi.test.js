import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  categoryInfoRequestKey,
  fetchCategoryInfo,
  fetchCategorySuggestions,
  isAutoCategorized,
  needsCategory,
  rememberCategory,
  rememberableMerchant,
  suggestionForRow,
  suggestionRequestKey,
} from '../categorizationApi.js';

const A = 'a'.repeat(32);
const B = 'b'.repeat(32);
const row = (extra) => ({ ledgerId: A, rowVersion: 1, type: 'debit', bucket: 'Uncategorized', category: 'Uncategorized', ...extra });
const swiggy = { ledgerId: A, bucket: 'Wants', category: 'Food Delivery', confidence: 0.9, reason: 'Known merchant: swiggy', source: 'rule' };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('category suggestions', () => {
  it('treats only uncategorized and catch-all spending rows as needing a category', () => {
    expect(needsCategory(row())).toBe(true);
    expect(needsCategory(row({ bucket: 'Needs', category: 'Other Needs' }))).toBe(true);
    expect(needsCategory(row({ bucket: 'Needs', category: 'Uncategorized' }))).toBe(true);
    expect(needsCategory(row({ bucket: 'Wants', category: 'Shopping' }))).toBe(false);
    expect(needsCategory(row({ bucket: 'Wants', category: 'Team outing' }))).toBe(false);
    expect(needsCategory(row({ type: 'credit' }))).toBe(false);
    expect(needsCategory(row({ bucket: 'Savings', category: 'Other Savings', isInvestment: true }))).toBe(false);
    expect(needsCategory(null)).toBe(false);
  });

  it('shows a suggestion only while the row still needs one and never across buckets', () => {
    const byId = { [A]: swiggy };
    expect(suggestionForRow(row(), byId)).toEqual(swiggy);
    expect(suggestionForRow(row({ bucket: 'Wants', category: 'Other Wants' }), byId)).toEqual(swiggy);
    // The user tapped Need: a Wants suggestion must not be offered.
    expect(suggestionForRow(row({ bucket: 'Needs', category: 'Other Needs' }), byId)).toBeNull();
    // Already categorized since the suggestions were fetched.
    expect(suggestionForRow(row({ bucket: 'Wants', category: 'Food Delivery' }), byId)).toBeNull();
    expect(suggestionForRow(row({ ledgerId: B }), byId)).toBeNull();
    expect(suggestionForRow(row({ ledgerId: undefined }), byId)).toBeNull();
    expect(suggestionForRow(row(), undefined)).toBeNull();
  });

  it('builds a request key from the rows that could get a suggestion', () => {
    const rows = [row(), row({ ledgerId: B, bucket: 'Wants', category: 'Shopping' }), row({ ledgerId: undefined })];
    expect(suggestionRequestKey(rows)).toBe(`${A}:1`);
    expect(suggestionRequestKey([row({ rowVersion: 2 })])).toBe(`${A}:2`);
    expect(suggestionRequestKey([])).toBe('');
  });

  it('fetches with the sign-in token and indexes suggestions by ledger ID', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, json: async () => ({ suggestions: [swiggy] }) }));
    vi.stubGlobal('fetch', fetchMock);

    expect(await fetchCategorySuggestions('token-123')).toEqual({ [A]: swiggy });
    expect(fetchMock).toHaveBeenCalledWith('/api/categorization/suggestions', {
      method: 'GET',
      headers: { Authorization: 'Bearer token-123' },
    });
  });

  it('makes no request without a token and returns nothing on any failure', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    expect(await fetchCategorySuggestions('')).toEqual({});
    expect(fetchMock).not.toHaveBeenCalled();

    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, json: async () => ({}) })));
    expect(await fetchCategorySuggestions('token')).toEqual({});
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline'); }));
    expect(await fetchCategorySuggestions('token')).toEqual({});
  });
});

describe('auto-categorized tag', () => {
  const autoRow = { ledgerId: B, bucket: 'Needs', category: 'Groceries' };
  const saved = (extra) => row({ ledgerId: B, bucket: 'Needs', category: 'Groceries', ...extra });

  it('shows only while the row still has the category the app chose', () => {
    const auto = { [B]: autoRow };
    expect(isAutoCategorized(saved(), auto)).toBe(true);
    // The user changed the category or the bucket: the tag goes away at once.
    expect(isAutoCategorized(saved({ category: 'Rent' }), auto)).toBe(false);
    expect(isAutoCategorized(saved({ bucket: 'Wants', category: 'Shopping' }), auto)).toBe(false);
    expect(isAutoCategorized(saved({ ledgerId: A }), auto)).toBe(false);
    expect(isAutoCategorized(saved({ ledgerId: undefined }), auto)).toBe(false);
    expect(isAutoCategorized(saved({ type: 'credit' }), auto)).toBe(false);
    expect(isAutoCategorized(saved(), undefined)).toBe(false);
    expect(isAutoCategorized(null, auto)).toBe(false);
  });

  it('re-fetches whenever any saved row changes', () => {
    const rows = [saved(), row(), row({ ledgerId: undefined })];
    expect(categoryInfoRequestKey(rows)).toBe(`${A}:1,${B}:1`);
    expect(categoryInfoRequestKey([saved({ rowVersion: 2 })])).toBe(`${B}:2`);
    expect(categoryInfoRequestKey([])).toBe('');
  });

  it('fetches suggestions and auto-categorized rows in one request', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({
        suggestions: [swiggy],
        autoCategorized: [autoRow],
        rememberable: [{ ledgerId: A, merchant: 'swiggy' }],
      }),
    }));
    vi.stubGlobal('fetch', fetchMock);

    expect(await fetchCategoryInfo('token-123')).toEqual({
      suggestions: { [A]: swiggy },
      autoCategorized: { [B]: autoRow },
      rememberable: { [A]: { ledgerId: A, merchant: 'swiggy' } },
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('returns empty results without a token, on failure, or from an older server', async () => {
    const empty = { suggestions: {}, autoCategorized: {}, rememberable: {} };
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    expect(await fetchCategoryInfo('')).toEqual(empty);
    expect(fetchMock).not.toHaveBeenCalled();

    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, json: async () => ({}) })));
    expect(await fetchCategoryInfo('token')).toEqual(empty);
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline'); }));
    expect(await fetchCategoryInfo('token')).toEqual(empty);
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ suggestions: [swiggy] }) })));
    expect(await fetchCategoryInfo('token')).toEqual({
      suggestions: { [A]: swiggy },
      autoCategorized: {},
      rememberable: {},
    });
  });
});

describe('remember for future payments', () => {
  const rememberable = { [A]: { ledgerId: A, merchant: 'campus cafe' } };
  const choice = { ledgerId: A, bucket: 'Wants', category: 'Eating Out' };

  it('is offered only when the merchant of a spending row can be identified', () => {
    expect(rememberableMerchant(row(), rememberable)).toBe('campus cafe');
    // Also for a row that already has a category: the user may be changing it.
    expect(rememberableMerchant(row({ bucket: 'Wants', category: 'Shopping' }), rememberable)).toBe('campus cafe');
    expect(rememberableMerchant(row({ ledgerId: B }), rememberable)).toBeNull();
    expect(rememberableMerchant(row({ ledgerId: undefined }), rememberable)).toBeNull();
    expect(rememberableMerchant(row({ type: 'credit' }), rememberable)).toBeNull();
    expect(rememberableMerchant(row({ isInvestment: true }), rememberable)).toBeNull();
    expect(rememberableMerchant(row(), undefined)).toBeNull();
    expect(rememberableMerchant(null, rememberable)).toBeNull();
  });

  it('sends only the row id and the saved category, with the sign-in token', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, json: async () => ({ remembered: true }) }));
    vi.stubGlobal('fetch', fetchMock);

    expect(await rememberCategory('token-123', { ...choice, note: 'Campus Cafe', amount: 450 })).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith('/api/categorization/remember', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer token-123' },
      body: JSON.stringify(choice),
    });
  });

  it('makes no request when signed out or when something is missing', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    expect(await rememberCategory('', choice)).toBe(false);
    expect(await rememberCategory('token', { ...choice, ledgerId: undefined })).toBe(false);
    expect(await rememberCategory('token', { ...choice, category: '' })).toBe(false);
    expect(await rememberCategory('token')).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('reports failure without throwing when the server refuses or is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, json: async () => ({ error: 'Save first' }) })));
    expect(await rememberCategory('token', choice)).toBe(false);
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline'); }));
    expect(await rememberCategory('token', choice)).toBe(false);
  });
});
