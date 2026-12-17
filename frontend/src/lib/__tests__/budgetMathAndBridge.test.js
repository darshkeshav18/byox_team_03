import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi, afterEach } from 'vitest';
import sharedFixtures from '../../../../shared/fixtures/budget_math_fixtures.json';
import {
  computeDashboardSummary,
  computeGoalProgress,
  computeInvestmentSummary,
  computeMonthlyAudit,
  computeMonthlySpentByCategory,
  computeSubscriptionsSummary,
  effectiveIncome,
  evaluateThresholdNotification,
  formatNumber,
  getFoodDeliveryStats,
  getMoMHistory,
  normalizeSplits,
} from '../budgetMath.js';
import { buildAbsoluteReportUrl, fetchAdminAnalytics } from '../api.js';
import TourTooltip, { TOUR_STEPS_META } from '../../components/TourTooltip.jsx';
import {
  hasNativeVoiceInput,
  isAndroidWebView,
  notifyLoginSuccess,
  notifyLogout,
  registerForceReloadHandler,
  startNativeVoiceInput,
  syncSavingsThresholdToAndroid,
  triggerSystemNotification,
} from '../../bridge/androidBridge.js';

describe('Shared budget_math_fixtures.json parity', () => {
  it('matches slider normalization cases', () => {
    sharedFixtures.slider_normalization_cases.forEach((c) => {
      const actual = normalizeSplits(c.needs, c.wants, c.savings, c.active_slider);
      expect(actual).toEqual(c.expected);
      expect(actual.needs + actual.wants + actual.savings).toBe(100);
    });
  });

  it('matches unified effective_income sample case (80k base + 10k credits = 90k)', () => {
    const c = sharedFixtures.unified_income_sample_case;
    expect(effectiveIncome(c.profile.income, c.expenses, c.reference_date)).toBe(c.expected.effectiveIncome);

    const dash = computeDashboardSummary(c.profile, c.expenses, c.reference_date);
    expect(dash.effectiveIncome).toBe(c.expected.effectiveIncome);
    expect(dash.baseIncome).toBe(c.expected.baseIncome);
    expect(dash.monthlyCredits).toBe(c.expected.monthlyCredits);
    expect(dash.totalSpent).toBe(c.expected.totalSpent);
    expect(dash.totalSaved).toBe(c.expected.totalSaved);
    expect(dash.remaining).toBe(c.expected.remaining);

    Object.entries(c.expected.buckets).forEach(([bucket, expBucket]) => {
      Object.entries(expBucket).forEach(([key, val]) => {
        expect(dash.buckets[bucket][key]).toBe(val);
      });
    });

    const audit = computeMonthlyAudit(c.profile, c.expenses, c.reference_date);
    expect(audit.effectiveIncome).toBe(c.expected.effectiveIncome);
    expect(audit.score).toBe(c.expected.auditScore);
    expect(audit.status).toBe(c.expected.auditStatus);

    const inv = computeInvestmentSummary(c.profile, c.expenses, c.reference_date);
    expect(inv.investedPercent).toBe(c.expected.investedPercent);
    expect(inv.projected5Yr).toBe(c.expected.projected5Yr);
  });

  it('matches goal progress, non-compliant audit, and subscription merge fixtures', () => {
    sharedFixtures.goal_progress_cases.forEach((g) => {
      const res = computeGoalProgress(g.goal, g.effective_income, g.savings_split, g.expenses, g.reference_date);
      Object.entries(g.expected).forEach(([k, v]) => {
        expect(res[k]).toBe(v);
      });
    });

    const nc = sharedFixtures.audit_non_compliant_case;
    const audit = computeMonthlyAudit(nc.profile, nc.expenses, nc.reference_date);
    expect(audit.effectiveIncome).toBe(nc.expected.effectiveIncome);
    expect(audit.score).toBe(nc.expected.score);
    expect(audit.status).toBe(nc.expected.status);

    const sc = sharedFixtures.subscription_merge_case;
    const subs = computeSubscriptionsSummary(sc.subscriptions, sc.expenses, sc.wants_budget, sc.reference_date);
    expect(subs.subscriptions).toHaveLength(sc.expected.count);
    expect(subs.monthlyDrain).toBe(sc.expected.monthlyDrain);
    expect(subs.forgottenCount).toBe(sc.expected.forgottenCount);
    expect(subs.nextRenewal.name).toBe(sc.expected.nextRenewalName);
    expect(subs.nextRenewal.daysLeft).toBe(sc.expected.nextRenewalDaysLeft);
  });

  it('formats Indian numbers accurately', () => {
    expect(formatNumber(125000)).toBe('1,25,000');
    expect(formatNumber(1500000)).toBe('15,00,000');
    expect(formatNumber(1234.5)).toBe('1,234.50');
  });
});

describe('AndroidBridge wrapper feature detection & signatures', () => {
  afterEach(() => {
    delete globalThis.window;
  });

  it('degrades safely in standard browsers when window.AndroidBridge is absent', () => {
    globalThis.window = {};
    expect(isAndroidWebView()).toBe(false);
    expect(notifyLoginSuccess('jwt.token.here')).toBe(false);
    expect(notifyLogout()).toBe(false);
    expect(syncSavingsThresholdToAndroid(80000, 16000, '9876543210')).toBe(false);
    expect(triggerSystemNotification('Title', 'Body')).toBe(false);
  });

  it('forwards exact method calls & registers forceReloadDashboard when AndroidBridge is present', () => {
    const mockBridge = {
      onLoginSuccess: vi.fn(),
      onLogout: vi.fn(),
      updateSavingsThreshold: vi.fn(),
      triggerSystemNotification: vi.fn(),
    };
    globalThis.window = { AndroidBridge: mockBridge };

    expect(isAndroidWebView()).toBe(true);
    expect(notifyLoginSuccess('eyJ.jwt.token')).toBe(true);
    expect(mockBridge.onLoginSuccess).toHaveBeenCalledWith('eyJ.jwt.token');

    expect(syncSavingsThresholdToAndroid(90000, 18000, '9988776655')).toBe(true);
    expect(mockBridge.updateSavingsThreshold).toHaveBeenCalledWith(90000, 18000, '9988776655');

    expect(triggerSystemNotification('Warn', 'Budget at 80%')).toBe(true);
    expect(mockBridge.triggerSystemNotification).toHaveBeenCalledWith('Warn', 'Budget at 80%');

    expect(notifyLogout()).toBe(true);
    expect(mockBridge.onLogout).toHaveBeenCalledTimes(1);

    const reloadSpy = vi.fn();
    const cleanup = registerForceReloadHandler(reloadSpy);
    expect(typeof globalThis.window.forceReloadDashboard).toBe('function');
    globalThis.window.forceReloadDashboard();
    expect(reloadSpy).toHaveBeenCalledTimes(1);
    cleanup();
    expect(globalThis.window.forceReloadDashboard).toBeUndefined();
  });
});

describe('Phase 6b analytics, threshold alerts, and report URLs', () => {
  afterEach(() => {
    delete globalThis.window;
  });

  it('computes food delivery stats, category spend, and MoM fallback accurately', () => {
    const profile = { income: 100000, budgetSplits: { needs: 50, wants: 30, savings: 20 } };
    const expenses = [
      { id: '1', amount: 600, bucket: 'Wants', category: 'Food Delivery', date: '2026-06-02', type: 'debit' },
      { id: '2', amount: 400, bucket: 'Wants', category: 'Food Delivery', date: '2026-06-05', type: 'debit' },
      { id: '3', amount: 25000, bucket: 'Needs', category: 'Rent', date: '2026-06-01', type: 'debit' },
    ];
    expect(getFoodDeliveryStats(expenses, '2026-06-10')).toEqual({ total: 1000, count: 2, avg: 500 });
    expect(computeMonthlySpentByCategory(expenses, '2026-06-10')).toEqual({
      'Food Delivery': 1000,
      Rent: 25000,
    });
    const mom = getMoMHistory(profile, expenses, '2026-06-10');
    expect(mom.labels).toHaveLength(3);
    expect(mom.needs).toEqual([45000, 48000, 25000]);
    expect(mom.wants[2]).toBe(1000);
  });

  it('evaluates 50% and 100% budget thresholds without duplicate alerts for lower bands', () => {
    const profile = { income: 100000, budgetSplits: { needs: 50, wants: 30, savings: 20 } };
    const prefs = { notifications: { overspend: true }, warnedThresholds: {} };
    const t1 = { id: 'tx1', amount: 26000, bucket: 'Needs', category: 'Rent', date: '2026-06-05', type: 'debit' };
    const r1 = evaluateThresholdNotification(t1, profile, [t1], prefs, '', '2026-06-10');
    expect(r1.notification.threshold).toBe(50);
    expect(r1.updatedPreferences.warnedThresholds['2026-06'].Needs['50']).toBe(true);

    // Repeating under same threshold band should not re-trigger
    const t2 = { id: 'tx2', amount: 1000, bucket: 'Needs', category: 'Groceries', date: '2026-06-06', type: 'debit' };
    const r2 = evaluateThresholdNotification(
      t2,
      profile,
      [t1, t2],
      r1.updatedPreferences,
      r1.nextLastNotifiedTxnId,
      '2026-06-10',
    );
    expect(r2.notification).toBeNull();
  });

  it('builds absolute report download URLs with dl_token for browser/Android DownloadManager', () => {
    globalThis.window = { location: { origin: 'https://moneywise.example.com' } };
    expect(buildAbsoluteReportUrl('pdf', 'tok_abc+123')).toBe(
      'https://moneywise.example.com/api/report/pdf?dl_token=tok_abc%2B123',
    );
    expect(buildAbsoluteReportUrl('pptx', 'tok_xyz')).toBe(
      'https://moneywise.example.com/api/report/pptx?dl_token=tok_xyz',
    );
  });
});

describe('Phase 6c walkthrough tour & admin API helper', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('defines all 9 sequential walkthrough tour steps and renders Skip + Done actions', () => {
    expect(Object.keys(TOUR_STEPS_META).map(Number)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(TOUR_STEPS_META[6].tab).toBe('investments');
    expect(TOUR_STEPS_META[9].tab).toBe('settings');

    const step1Html = renderToStaticMarkup(
      React.createElement(TourTooltip, { step: 1, activeTourStep: 1, onDismiss: () => {} }),
    );
    expect(step1Html).toContain('Skip');
    expect(step1Html).toContain('Got It');

    const step9Html = renderToStaticMarkup(
      React.createElement(TourTooltip, { step: 9, activeTourStep: 9, onDismiss: () => {} }),
    );
    expect(step9Html).toContain('Skip');
    expect(step9Html).toContain('Done');
  });

  it('invokes native Android voice recognition bridge and delivers transcript callback', () => {
    const startVoiceRecognition = vi.fn(() => {
      globalThis.window.__moneywiseOnNativeSpeech('spent 250 on lunch', '');
    });
    vi.stubGlobal('window', {
      AndroidBridge: { startVoiceRecognition },
    });
    expect(hasNativeVoiceInput()).toBe(true);
    const onResult = vi.fn();
    expect(startNativeVoiceInput(onResult, 'en-IN')).toBe(true);
    expect(startVoiceRecognition).toHaveBeenCalledWith('en-IN');
    expect(onResult).toHaveBeenCalledWith({ transcript: 'spent 250 on lunch', error: '' });
  });

  it('sends Bearer JWT to /api/admin/analytics and preserves HTTP error status on 403', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 403,
      text: async () => JSON.stringify({ error: 'Admin access required' }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(fetchAdminAnalytics('jwt_regular')).rejects.toMatchObject({
      message: 'Admin access required',
      status: 403,
    });
    expect(fetchMock).toHaveBeenCalledWith('/api/admin/analytics', {
      method: 'GET',
      headers: { Authorization: 'Bearer jwt_regular' },
    });
  });
});
