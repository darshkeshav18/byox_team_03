import { describe, it, expect } from 'vitest';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  computeDashboardSummary,
  computeMonthlyAudit,
  computeMonthlySpent,
  computeSubscriptionsSummary,
  countsAsSpend,
  evaluateBudgetAlerts,
  getMoMHistory,
} from '../budgetMath.js';
import AccountsTab from '../../components/AccountsTab.jsx';
import AccountModal from '../../components/AccountModal.jsx';
import ExpensesTab from '../../components/ExpensesTab.jsx';
import DashboardTab from '../../components/DashboardTab.jsx';

const MATH_FIXTURES = JSON.parse(
  readFileSync(resolve(__dirname, '../../../../shared/fixtures/budget_math_fixtures.json'), 'utf8'),
);

describe('Multi-Account Shared Fixtures & Guest Mode Exclusions', () => {
  it('matches all Python multi_account_cases in budget_math_fixtures.json', () => {
    for (const mc of MATH_FIXTURES.multi_account_cases) {
      const refDate = new Date(`${mc.reference_date}T00:00:00Z`);
      const summary = computeDashboardSummary(mc.profile, mc.expenses, refDate, mc.accounts);
      expect(summary.effectiveIncome).toBe(mc.expected.effectiveIncome);
      expect(summary.buckets.Needs.spent).toBe(mc.expected.needsSpent);
      expect(summary.buckets.Wants.spent).toBe(mc.expected.wantsSpent);
      expect(summary.buckets.Savings.spent).toBe(mc.expected.savingsSpent);
      expect(summary.totalSpent).toBe(mc.expected.totalSpent);
      expect(summary.remaining).toBe(mc.expected.remaining);
      expect(summary.availableBalance).toBe(mc.expected.availableBalance);
      expect(summary.balanceSource).toBe(mc.expected.balanceSource);
    }
  });

  it('excludes transfers from MoM charts, audits, subscription detection, and budget alerts', () => {
    const mc = MATH_FIXTURES.multi_account_cases[0];
    const refDate = new Date(`${mc.reference_date}T00:00:00Z`);
    const audit = computeMonthlyAudit(mc.profile, mc.expenses, refDate, mc.accounts);
    expect(audit.totalSpent).toBe(1950);

    const mom = getMoMHistory(mc.profile, mc.expenses, refDate, mc.accounts);
    expect(mom.needs[2]).toBe(450);
    expect(mom.wants[2]).toBe(1500);

    const subs = computeSubscriptionsSummary([], mc.expenses, 15000, refDate, mc.accounts);
    expect(subs.monthlyDrain).toBe(0);

    const alerts = evaluateBudgetAlerts(mc.profile, mc.expenses, [], refDate, mc.accounts);
    expect(alerts).toEqual([]);

    expect(countsAsSpend(mc.expenses[3])).toBe(false); // CC bill pay transfer
  });

  it('allows flipping a transfer row back to expense in Guest Mode and updates totals', () => {
    const base = {
      profile: { income: 50000, budgetSplits: { needs: 50, wants: 30, savings: 20 } },
      ref: new Date('2026-12-10T00:00:00Z'),
    };
    const transferRow = {
      id: 'x1',
      amount: 4000,
      type: 'debit',
      kind: 'transfer',
      bucket: 'Transfer',
      category: 'Credit Card Payment',
      date: '2026-12-10',
    };
    expect(computeMonthlySpent([transferRow], base.ref).Wants).toBe(0);
    const flipped = { ...transferRow, kind: 'expense', bucket: 'Wants', category: 'Shopping' };
    expect(computeMonthlySpent([flipped], base.ref).Wants).toBe(4000);
  });
});

describe('Multi-Account UI Components (SSR)', () => {
  it('renders AccountsTab, AccountModal, Transfer badges, and new-account banner', () => {
    const accounts = MATH_FIXTURES.multi_account_cases[0].accounts.map((a, idx) => ({
      ...a,
      needsSetup: idx === 2,
      transactionCount: 2,
      currentMonthSpend: idx === 2 ? 1500 : 450,
    }));

    const accountsHtml = renderToStaticMarkup(
      React.createElement(AccountsTab, {
        accounts,
        onOpenAccountModal: () => {},
        onUpdateAccount: () => {},
        onMergeAccounts: () => {},
        onDeactivateAccount: () => {},
        onFilterLedgerByAccount: () => {},
      }),
    );
    expect(accountsHtml).toContain('SBI Daily');
    expect(accountsHtml).toContain('Not tracked');
    expect(accountsHtml).toContain('New account detected');

    const modalHtml = renderToStaticMarkup(
      React.createElement(AccountModal, { isOpen: true, editingAccount: accounts[0], onClose: () => {}, onSave: () => {} }),
    );
    expect(modalHtml).toContain('Configure Account');
    expect(modalHtml).toContain('Last 4 Digits Only');

    const expensesHtml = renderToStaticMarkup(
      React.createElement(ExpensesTab, {
        expenses: MATH_FIXTURES.multi_account_cases[0].expenses,
        accounts,
        onFlipTransactionKind: () => {},
        onOpenExpenseModal: () => {},
        onDeleteExpense: () => {},
      }),
    );
    expect(expensesHtml).toContain('Transfer');
    expect(expensesHtml).toContain('excluded from 50/30/20 spending totals');

    const dashHtml = renderToStaticMarkup(
      React.createElement(DashboardTab, {
        profile: MATH_FIXTURES.multi_account_cases[0].profile,
        expenses: MATH_FIXTURES.multi_account_cases[0].expenses,
        accounts,
        selectedAccountId: 'all',
        hideBalance: false,
      }),
    );
    expect(dashHtml).toContain('New account detected');
    expect(dashHtml).toContain('Account Scope');

    expect(accountsHtml).toContain('Delete');
    expect(dashHtml).not.toContain('border-left:4px solid var(--color-needs)');
  });
});
