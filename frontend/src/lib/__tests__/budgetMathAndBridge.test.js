import { describe, expect, it, vi, afterEach } from 'vitest';
import sharedFixtures from '../../../../shared/fixtures/budget_math_fixtures.json';
import {
  computeDashboardSummary,
  computeGoalProgress,
  computeInvestmentSummary,
  computeMonthlyAudit,
  computeSubscriptionsSummary,
  effectiveIncome,
  formatNumber,
  normalizeSplits,
} from '../budgetMath.js';
import {
  isAndroidWebView,
  notifyLoginSuccess,
  notifyLogout,
  registerForceReloadHandler,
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
