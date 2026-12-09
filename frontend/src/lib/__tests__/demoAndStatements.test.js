import { describe, it, expect } from 'vitest';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  buildDemoIngestTimestamp,
  buildVerifiedCsv,
  MAX_STATEMENT_CSV_BYTES,
  verificationStatusForRow,
} from '../categorizationApi.js';
import DemoCapturePanel from '../../components/DemoCapturePanel.jsx';
import ExpensesTab from '../../components/ExpensesTab.jsx';

describe('Demo timestamp and CSV verification helpers', () => {
  it('enforces monotonic +6s spacing and shifts 00:00-05:29 IST captures onto the same IST day', () => {
    // 2026-12-09 01:00 IST is 2026-12-08 19:30 UTC (different UTC vs IST date!)
    const earlyIstMs = Date.UTC(2026, 11, 8, 19, 30, 0);
    const shifted = buildDemoIngestTimestamp(0, earlyIstMs);
    expect(new Date(shifted).toISOString().slice(0, 10)).toBe('2026-12-09');

    // Daytime IST keeps real timestamp and bumps +6000ms for rapid clicks
    const noonIstMs = Date.UTC(2026, 11, 9, 7, 0, 0);
    const first = buildDemoIngestTimestamp(0, noonIstMs);
    const second = buildDemoIngestTimestamp(first, noonIstMs + 500);
    expect(second - first).toBeGreaterThanOrEqual(6000);
  });

  it('matches verification status only while rowVersion is unchanged', () => {
    const map = {
      l1: { rowVersion: 2, status: 'Corrected' },
      l2: { rowVersion: 1, status: 'Verified' },
    };
    expect(verificationStatusForRow({ ledgerId: 'l1', rowVersion: 2 }, map)).toBe('Corrected');
    expect(verificationStatusForRow({ ledgerId: 'l1', rowVersion: 3 }, map)).toBeNull();
    expect(verificationStatusForRow({ ledgerId: 'missing', rowVersion: 1 }, map)).toBeNull();
  });

  it('builds formula-injection-safe CSV from verified/corrected rows only', () => {
    expect(MAX_STATEMENT_CSV_BYTES).toBe(1_048_576);
    const rows = [
      { ledgerId: 'l1', rowVersion: 1, date: '2026-12-05', type: 'debit', note: '=CMD|calc', amount: 450, bucket: 'Needs', category: 'Utilities' },
      { ledgerId: 'l2', rowVersion: 2, date: '2026-12-06', type: 'debit', note: 'Swiggy', amount: 300, bucket: 'Wants', category: 'Food Delivery' },
      { ledgerId: 'l3', rowVersion: 1, date: '2026-12-07', type: 'debit', note: 'Unverified Row', amount: 100, bucket: 'Wants', category: 'Shopping' },
    ];
    const map = {
      l1: { rowVersion: 1, status: 'Verified' },
      l2: { rowVersion: 2, status: 'Corrected' },
    };
    const csv = buildVerifiedCsv(rows, map);
    const lines = csv.split('\n');
    expect(lines).toHaveLength(3);
    expect(lines[1]).toContain("'=CMD|calc");
    expect(lines[1]).toContain('Verified');
    expect(lines[2]).toContain('Corrected');
    expect(csv).not.toContain('Unverified Row');
  });
});

describe('Demo UI gating in Components', () => {
  it('renders nothing for non-demo users in DemoCapturePanel', () => {
    const html = renderToStaticMarkup(
      React.createElement(DemoCapturePanel, { demoEnabled: false }),
    );
    expect(html).toBe('');
  });

  it('renders DemoCapturePanel when demoEnabled is true', () => {
    const html = renderToStaticMarkup(
      React.createElement(DemoCapturePanel, { demoEnabled: true }),
    );
    expect(html).toContain('id="demo-capture-panel"');
    expect(html).toContain('Live Classroom Demo Console');
  });

  it('shows Suggested confidence/reason and hides Demo panel & Verify CSV when unauthenticated', () => {
    const html = renderToStaticMarkup(
      React.createElement(ExpensesTab, {
        expenses: [
          {
            id: 'e1',
            ledgerId: 'a'.repeat(32),
            rowVersion: 1,
            date: new Date().toISOString().slice(0, 10),
            bucket: 'Needs',
            category: 'Groceries',
            note: 'BigBasket',
            amount: 500,
            type: 'debit',
          },
        ],
        demoEnabled: false,
        verificationMap: { ['a'.repeat(32)]: { rowVersion: 1, status: 'Verified' } },
        onOpenExpenseModal: () => {},
        onDeleteExpense: () => {},
      }),
    );
    expect(html).not.toContain('id="demo-capture-panel"');
    expect(html).not.toContain('id="btn-verify-statement-csv"');
    expect(html).toContain('Verified');
  });
});
