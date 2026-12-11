import { describe, it, expect } from 'vitest';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { computeFinancialHealthScore } from '../healthScore.js';
import { parseVoiceExpense } from '../voiceParser.js';
import LegalPage from '../../components/LegalPage.jsx';
import NotFoundPage from '../../components/NotFoundPage.jsx';
import VoiceQuickAddModal from '../../components/VoiceQuickAddModal.jsx';
import BugReportModal from '../../components/BugReportModal.jsx';

describe('Financial Health Score & Trend (Multi-Account Aware)', () => {
  const refDate = new Date(2026, 11, 10); // Dec 10, 2026

  it('scores a disciplined 50/30/20 month highly with a 6-month trend', () => {
    const profile = {
      profession: 'Salaried',
      income: 100000,
      budgetSplits: { needs: 50, wants: 30, savings: 20 },
    };
    const expenses = [
      { id: '1', amount: 20000, type: 'debit', bucket: 'Savings', category: 'Mutual Funds', date: '2026-12-03', note: 'SIP' },
      { id: '2', amount: 25000, type: 'debit', bucket: 'Needs', category: 'Rent', date: '2026-12-02', note: 'Rent' },
      { id: '3', amount: 1000, type: 'debit', bucket: 'Needs', category: 'Groceries', date: '2026-12-04', note: 'Groceries' },
      { id: '4', amount: 950, type: 'debit', bucket: 'Wants', category: 'Dining Out', date: '2026-12-06', note: 'Lunch' },
      { id: '5', amount: 1050, type: 'debit', bucket: 'Wants', category: 'Dining Out', date: '2026-12-08', note: 'Dinner' },
    ];
    const subs = [{ id: 's1', name: 'Spotify', cost: 199, lastUsedDate: '2026-12-08' }];

    const res = computeFinancialHealthScore(profile, expenses, subs, refDate);
    expect(res.score).toBeGreaterThanOrEqual(85);
    expect(res.score).toBeLessThanOrEqual(100);
    expect(res.grade).toBe('Strong');
    expect(res.factors.map((f) => f.weight)).toEqual([30, 25, 15, 15, 15]);
    expect(res.trend).toHaveLength(6);
    expect(res.trend[0].month).toBe('2026-07');
    expect(res.trend[5].month).toBe('2026-12');
  });

  it('excludes transfers and includeInBudget=false accounts from Financial Health Score', () => {
    const profile = {
      profession: 'Salaried',
      income: 80000,
      budgetSplits: { needs: 50, wants: 30, savings: 20 },
    };
    const accounts = [
      { id: 'sbi-1', bank: 'SBI', includeInBudget: true, includeInBalance: true, active: true },
      { id: 'axis-2', bank: 'Axis', includeInBudget: false, includeInBalance: false, active: true },
    ];
    const baseTxns = [
      { id: 't1', amount: 16000, type: 'debit', kind: 'expense', accountId: 'sbi-1', bucket: 'Savings', category: 'Mutual Funds', date: '2026-12-03' },
      { id: 't2', amount: 15000, type: 'debit', kind: 'expense', accountId: 'sbi-1', bucket: 'Needs', category: 'Rent', date: '2026-12-02' },
      { id: 't3', amount: 1200, type: 'debit', kind: 'expense', accountId: 'sbi-1', bucket: 'Wants', category: 'Dining Out', date: '2026-12-05' },
    ];
    const withTransfersAndExcluded = [
      ...baseTxns,
      { id: 't-xfer', amount: 45000, type: 'debit', kind: 'transfer', accountId: 'axis-2', bucket: 'Transfer', category: 'Credit Card Payment', date: '2026-12-06' },
      { id: 't-excl', amount: 30000, type: 'debit', kind: 'expense', accountId: 'axis-2', bucket: 'Wants', category: 'Shopping', date: '2026-12-07' },
    ];

    const s1 = computeFinancialHealthScore(profile, baseTxns, [], refDate, accounts);
    const s2 = computeFinancialHealthScore(profile, withTransfersAndExcluded, [], refDate, accounts);
    expect(s2.score).toBe(s1.score);
    expect(s2.factors).toEqual(s1.factors);
  });

  it('penalizes zero savings, overspent buckets, unused subs, and outlier spikes', () => {
    const profile = {
      profession: 'Salaried',
      income: 30000,
      budgetSplits: { needs: 50, wants: 30, savings: 20 },
    };
    const expenses = [
      { id: 'r1', amount: 22000, type: 'debit', bucket: 'Needs', category: 'Groceries', date: '2026-12-02', note: 'Bulk' },
      { id: 'r2', amount: 25000, type: 'debit', bucket: 'Wants', category: 'Shopping', date: '2026-12-05', note: 'Phone' },
      { id: 'r3', amount: 300, type: 'debit', bucket: 'Wants', category: 'Dining Out', date: '2026-12-06', note: 'Tea' },
      { id: 'r4', amount: 400, type: 'debit', bucket: 'Uncategorized', category: 'Uncategorized', date: '2026-12-07', note: 'Misc' },
    ];
    const subs = [{ id: 'rs1', name: 'Old Gym', cost: 4000, lastUsedDate: '2026-09-01' }];

    const res = computeFinancialHealthScore(profile, expenses, subs, refDate);
    expect(res.score).toBeLessThan(45);
    expect(['Needs Attention', 'Fair']).toContain(res.grade);
  });
});

describe('Voice Quick-Add Parser', () => {
  it('parses natural spoken expenses into structured buckets and categories', () => {
    const lunch = parseVoiceExpense('spent 250 on lunch', '2026-12-10');
    expect(lunch.ok).toBe(true);
    expect(lunch.expense).toMatchObject({
      amount: 250,
      type: 'debit',
      kind: 'expense',
      bucket: 'Wants',
      category: 'Dining Out',
      date: '2026-12-10',
    });

    const groceries = parseVoiceExpense('paid ₹1,450 for groceries via UPI', '2026-12-10');
    expect(groceries.ok).toBe(true);
    expect(groceries.expense).toMatchObject({
      amount: 1450,
      type: 'debit',
      bucket: 'Needs',
      category: 'Groceries',
    });

    const salary = parseVoiceExpense('received 5000 bonus', '2026-12-10');
    expect(salary.ok).toBe(true);
    expect(salary.expense).toMatchObject({
      amount: 5000,
      type: 'credit',
      kind: 'income',
      bucket: 'Savings',
      category: 'Other Income',
    });

    const sip = parseVoiceExpense('invested 3000 in mutual funds', '2026-12-10');
    expect(sip.ok).toBe(true);
    expect(sip.expense).toMatchObject({
      amount: 3000,
      bucket: 'Savings',
      category: 'Mutual Funds',
      isInvestment: true,
    });

    const wordsYesterday = parseVoiceExpense('spent two hundred fifty on coffee yesterday', '2026-12-10');
    expect(wordsYesterday.ok).toBe(true);
    expect(wordsYesterday.expense).toMatchObject({
      amount: 250,
      bucket: 'Wants',
      category: 'Dining Out',
      date: '2026-12-09',
    });
  });

  it('rejects empty transcripts, missing numbers, or negative/zero amounts', () => {
    expect(parseVoiceExpense('   ').ok).toBe(false);
    expect(parseVoiceExpense('bought coffee today').ok).toBe(false);
    expect(parseVoiceExpense('spent -200 on lunch').ok).toBe(false);
    expect(parseVoiceExpense('spent 0 on lunch').ok).toBe(false);
  });
});

describe('Legal, 404, Voice Modal & Bug Report Components (SSR)', () => {
  it('renders Privacy Policy, Terms, Custom 404, Voice Quick-Add, and Bug Report modals cleanly', () => {
    const privacyHtml = renderToStaticMarkup(React.createElement(LegalPage, { type: 'privacy', onBack: () => {} }));
    expect(privacyHtml).toContain('Privacy Policy');
    expect(privacyHtml).toContain('Bearer JWT');

    const termsHtml = renderToStaticMarkup(React.createElement(LegalPage, { type: 'terms', onBack: () => {} }));
    expect(termsHtml).toContain('Terms &amp; Conditions');

    const notFoundHtml = renderToStaticMarkup(
      React.createElement(NotFoundPage, { pathname: '/bad-route', onGoHome: () => {} }),
    );
    expect(notFoundHtml).toContain('404');
    expect(notFoundHtml).toContain('/bad-route');

    const voiceHtml = renderToStaticMarkup(
      React.createElement(VoiceQuickAddModal, {
        isOpen: true,
        accounts: [{ id: 'a1', nickname: 'SBI Daily', maskedLast4: '1234', active: true }],
        onClose: () => {},
        onSaveExpense: () => {},
      }),
    );
    expect(voiceHtml).toContain('Voice Quick-Add');
    expect(voiceHtml).toContain('spent 250 on lunch');

    const bugHtml = renderToStaticMarkup(
      React.createElement(BugReportModal, { isOpen: true, onClose: () => {} }),
    );
    expect(bugHtml).toContain('Report a Bug');
    expect(bugHtml).toContain('Submit Report');
  });
});
