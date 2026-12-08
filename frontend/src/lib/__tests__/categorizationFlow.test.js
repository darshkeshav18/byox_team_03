import { describe, expect, it } from 'vitest';
import { isAutoCategorized, suggestionForRow } from '../categorizationApi.js';
import { ledgerChanges, ledgerRows } from '../ledgerSync.js';

// What the server sends after the phone captured three made-up payments.
const AUTO = 'a'.repeat(32);
const UNKNOWN = 'b'.repeat(32);
const MEDIUM = 'c'.repeat(32);
const serverRow = (ledgerId, extra) => ({
  id: ledgerId.slice(0, 8),
  ledgerId,
  rowVersion: 1,
  amount: 450,
  type: 'debit',
  date: '2026-12-08',
  isRecurring: false,
  isInvestment: false,
  assetType: '',
  ...extra,
});
const loaded = () => ledgerRows([
  serverRow(AUTO, { bucket: 'Needs', category: 'Groceries', note: 'Swiggy Instamart' }),
  serverRow(UNKNOWN, { bucket: 'Uncategorized', category: 'Uncategorized', note: 'Alex Store' }),
  serverRow(MEDIUM, { bucket: 'Uncategorized', category: 'Uncategorized', note: 'BLINKITCOMMERCE' }),
]);
const info = {
  autoCategorized: { [AUTO]: { ledgerId: AUTO, bucket: 'Needs', category: 'Groceries' } },
  suggestions: { [MEDIUM]: { ledgerId: MEDIUM, bucket: 'Needs', category: 'Groceries', confidence: 0.75, reason: 'x', source: 'rule' } },
};

describe('auto-categorized payment in the ledger', () => {
  it('shows the category with an Auto tag and no Confirm step', () => {
    const [auto, unknown, medium] = loaded();
    expect(auto.category).toBe('Groceries');
    expect(isAutoCategorized(auto, info.autoCategorized)).toBe(true);
    expect(suggestionForRow(auto, info.suggestions)).toBeNull();

    // Unknown payee: saved, Uncategorized, nothing offered.
    expect(isAutoCategorized(unknown, info.autoCategorized)).toBe(false);
    expect(suggestionForRow(unknown, info.suggestions)).toBeNull();

    // Medium-confidence payee: Suggested badge only.
    expect(isAutoCategorized(medium, info.autoCategorized)).toBe(false);
    expect(suggestionForRow(medium, info.suggestions)).toEqual(info.suggestions[MEDIUM]);
  });

  it('saves a category change as an edit of the same payment, never a new one', () => {
    const before = loaded();
    const after = before.map((row) => (row.ledgerId === AUTO ? { ...row, bucket: 'Wants', category: 'Dining Out' } : row));

    const changes = ledgerChanges(before, after);

    expect(changes.creates).toEqual([]);
    expect(changes.deletes).toEqual([]);
    expect(changes.edits).toHaveLength(1);
    expect(changes.edits[0].ledgerId).toBe(AUTO);
    expect(changes.edits[0].rowVersion).toBe(1);
    expect(changes.edits[0].expense).toMatchObject({ ledgerId: AUTO, bucket: 'Wants', category: 'Dining Out' });

    // The tag goes away at once, before the server has even answered.
    expect(isAutoCategorized(after[0], info.autoCategorized)).toBe(false);
  });

  it('keeps the correction and the same id after the data is loaded again', () => {
    // What a refresh, reopening the app, or signing back in loads after the edit was saved.
    const reloaded = ledgerRows([
      serverRow(AUTO, { rowVersion: 2, bucket: 'Wants', category: 'Dining Out', note: 'Swiggy Instamart' }),
    ]);
    const afterEdit = { autoCategorized: {}, suggestions: {} };

    expect(reloaded[0].id).toBe(AUTO);
    expect(reloaded[0].ledgerId).toBe(AUTO);
    expect([reloaded[0].bucket, reloaded[0].category]).toEqual(['Wants', 'Dining Out']);
    expect(isAutoCategorized(reloaded[0], afterEdit.autoCategorized)).toBe(false);
    expect(suggestionForRow(reloaded[0], afterEdit.suggestions)).toBeNull();
    // Loading again with nothing changed produces no save at all.
    expect(ledgerChanges(reloaded, reloaded)).toEqual({ creates: [], edits: [], deletes: [] });
  });
});
