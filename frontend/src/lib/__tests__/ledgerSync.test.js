import { describe, expect, it } from 'vitest';
import { canSyncLedger, ledgerChanges, ledgerRows } from '../ledgerSync.js';

const first = { id: 'legacy-duplicate', ledgerId: 'a'.repeat(32), rowVersion: 3, amount: 100 };
const second = { ...first, ledgerId: 'b'.repeat(32), amount: 200, rowVersion: 4 };

describe('versioned ledger saves', () => {
  it('targets each duplicate legacy ID independently and sends only changes', () => {
    const [a, b] = ledgerRows([first, second]);
    expect(a.id).not.toBe(b.id);
    const added = { id: 'local-create', amount: 10 };
    const edited = { ...b, amount: 240 };
    expect(ledgerChanges([a, b], [edited, added])).toEqual({
      creates: [{ key: 'local-create', expense: added }],
      edits: [{ ledgerId: b.ledgerId, rowVersion: 4, expense: edited }],
      deletes: [{ ledgerId: a.ledgerId, rowVersion: 3 }],
    });
    expect(ledgerChanges([a, b], [a, b])).toEqual({ creates: [], edits: [], deletes: [] });
  });

  it('requires refresh for cached rows without versions and leaves guests local', () => {
    const cached = { id: 'legacy', amount: 100 };
    expect(() => ledgerChanges([cached], [])).toThrow(/please refresh/i);
    expect(canSyncLedger({ isGuest: true }, 'old-token')).toBe(false);
    expect(canSyncLedger({ isGuest: false }, '')).toBe(false);
    expect(canSyncLedger({ isGuest: false }, 'access-token')).toBe(true);
    expect(ledgerRows([cached])).toEqual([cached]);
  });
});
